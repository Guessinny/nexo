package com.nexo.blepoc.ble

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.content.Intent
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.app.NotificationCompat
import com.nexo.blepoc.MainActivity
import com.nexo.blepoc.net.NexoApiClient
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.security.MessageDigest
import java.util.ArrayDeque
import java.util.UUID
import java.util.concurrent.Executors
import kotlin.math.pow

data class DetectedBleDevice(
    val address: String,
    val macHash: String,
    val name: String,
    val rssi: Int,
    val medianRssi: Int,
    val isLocallyAdministeredMac: Boolean,
    val seenCount: Int,
    val lastSeenEpochMs: Long,
    val batteryLevel: Int? = null,
)

data class AntennaUiState(
    val isScanning: Boolean = false,
    val statusText: String = "Listo para prueba de campo v0.2",
    val devices: List<DetectedBleDevice> = emptyList(),
    val totalRawPackets: Long = 0L,
    val savedSummaryRows: Int = 0,
    val lat: Double? = null,
    val lon: Double? = null,
    val precisionGps: Float? = null,
    val highAccuracyMode: Boolean = false,
)

/**
 * Foreground Service real para Nexo 0.2.0:
 *  - Evita cierres agresivos de Android / HONOR MagicOS
 *  - Recolecta GPS real (LocationManager, compatible sin GMS)
 *  - Agrupa lecturas BLE por mac_hash en ventanas de 60 s con MEDIANA de RSSI
 *  - Persiste cada resumen en disco (FieldStore) para no perder datos
 *  - Actualiza la UI con throttling (1 vez/seg) para evitar saturación en calles densas
 */
class NexoAntennaService : Service() {

    private lateinit var store: FieldStore
    private lateinit var bluetoothManager: BluetoothManager
    private lateinit var locationManager: LocationManager
    private val mainHandler = Handler(Looper.getMainLooper())

    private val rawDevices = HashMap<String, BluetoothDevice>()
    private val liveDevices = LinkedHashMap<String, LiveEntry>()
    private val windowSamples = HashMap<String, WindowBucket>()

    private var activeGatt: BluetoothGatt? = null
    private var scanning = false
    private var highAccuracyMode = false
    private var totalRawPackets = 0L
    private var lastLocation: Location? = null
    private var lastUiTickMs = 0L
    private var lastFlushMs = 0L
    private var lastAutoUploadMs = 0L
    private var uploadingNow = false
    private var dirtyUi = false
    private val uploadExecutor = Executors.newSingleThreadExecutor()

    private class LiveEntry(
        val address: String,
        val macHash: String,
        var name: String,
        var rssi: Int,
        val isRandomMac: Boolean,
        var seenCount: Int,
        var lastSeenMs: Long,
        var battery: Int?,
        val rollingRssi: ArrayDeque<Int> = ArrayDeque(),
    )

    private class WindowBucket(
        val macHash: String,
        val isRandomMac: Boolean,
        val rssis: MutableList<Int> = mutableListOf(),
        var lastTimestampMs: Long = 0L,
        var battery: Int? = null,
    )

    private val locationListener = object : LocationListener {
        override fun onLocationChanged(location: Location) {
            lastLocation = location
            dirtyUi = true
        }
    }

    private val scanCallback = object : ScanCallback() {
        @SuppressLint("MissingPermission")
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val device = result.device ?: return
            val address = device.address ?: return
            val now = System.currentTimeMillis()
            val macHash = sha256Short(address)
            val isRandom = isRandomMac(address)
            val name = result.scanRecord?.deviceName ?: try {
                device.name
            } catch (_: SecurityException) {
                null
            } ?: "(Sin nombre)"

            rawDevices[address] = device
            totalRawPackets++

            val live = liveDevices.getOrPut(address) {
                LiveEntry(address, macHash, name, result.rssi, isRandom, 0, now, null)
            }
            if (name != "(Sin nombre)") live.name = name
            live.rssi = result.rssi
            live.seenCount++
            live.lastSeenMs = now
            live.rollingRssi.addLast(result.rssi)
            if (live.rollingRssi.size > 5) live.rollingRssi.removeFirst()

            // Agregar al bucket de ventana de 60 s (solo mac_hash + RSSI, sin nombres)
            val bucket = windowSamples.getOrPut(macHash) { WindowBucket(macHash, isRandom) }
            if (bucket.rssis.size < 200) bucket.rssis.add(result.rssi)
            bucket.lastTimestampMs = now
            if (live.battery != null) bucket.battery = live.battery

            dirtyUi = true
        }

        override fun onScanFailed(errorCode: Int) {
            scanning = false
            _state.value = _state.value.copy(
                isScanning = false,
                statusText = "Error de escaneo BLE (código $errorCode)",
            )
            updateNotification("Error BLE ($errorCode)")
        }
    }

    private val ticker = object : Runnable {
        override fun run() {
            if (!scanning) return
            val now = System.currentTimeMillis()

            // Flush de ventana cada 60 segundos hacia disco
            if (now - lastFlushMs >= FLUSH_INTERVAL_MS) {
                flushWindowToDisk()
                lastFlushMs = now
            }

            // Auto-subida periódica en segundo plano (si está habilitada y hay sesión)
            val prefs = getSharedPreferences(NexoApiClient.PREFS_NAME, Context.MODE_PRIVATE)
            val autoMinutes = prefs.getInt("auto_upload_minutes", 15)
            if (autoMinutes > 0 && !uploadingNow && now - lastAutoUploadMs >= autoMinutes * 60_000L) {
                lastAutoUploadMs = now
                triggerBackgroundUpload()
            }

            // Throttling de UI: máximo 1 actualización cada 1,000 ms
            if (dirtyUi && now - lastUiTickMs >= UI_THROTTLE_MS) {
                publishUiState()
                lastUiTickMs = now
                dirtyUi = false
            }

            mainHandler.postDelayed(this, 500L)
        }
    }

    override fun onCreate() {
        super.onCreate()
        store = FieldStore(this)
        bluetoothManager = getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
        locationManager = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        createNotificationChannel()
        _state.value = _state.value.copy(savedSummaryRows = store.countSavedRows())
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> {
                startForeground(NOTIFICATION_ID, buildNotification("Iniciando antena Nexo…"))
                startCollecting()
            }
            ACTION_STOP -> {
                stopCollecting()
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
            }
            ACTION_SET_HIGH_ACCURACY -> {
                val enabled = intent.getBooleanExtra(EXTRA_HIGH_ACCURACY, false)
                if (enabled != highAccuracyMode) {
                    highAccuracyMode = enabled
                    _state.value = _state.value.copy(highAccuracyMode = enabled)
                    if (scanning) restartBleScan()
                }
            }
            ACTION_READ_BATTERY -> {
                val addr = intent.getStringExtra(EXTRA_DEVICE_ADDRESS)
                if (addr != null) readBatteryLevel(addr)
            }
            ACTION_CLEAR_STORE -> {
                windowSamples.clear()
                liveDevices.clear()
                totalRawPackets = 0L
                store.clear()
                _state.value = _state.value.copy(
                    devices = emptyList(),
                    totalRawPackets = 0L,
                    savedSummaryRows = 0,
                    statusText = "Buffer limpiado. Listo para nueva captura.",
                )
            }
        }
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        stopCollecting()
        super.onDestroy()
    }

    @SuppressLint("MissingPermission")
    private fun startCollecting() {
        if (scanning) return
        val adapter = bluetoothManager.adapter
        if (adapter == null || !adapter.isEnabled) {
            _state.value = _state.value.copy(statusText = "Activa el Bluetooth del teléfono.")
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return
        }

        // Ubicación real: GPS con respaldo de red (sin depender de Google Play Services)
        try {
            if (locationManager.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
                locationManager.requestLocationUpdates(
                    LocationManager.GPS_PROVIDER,
                    10_000L,
                    5f,
                    locationListener,
                    Looper.getMainLooper(),
                )
            }
            if (locationManager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                locationManager.requestLocationUpdates(
                    LocationManager.NETWORK_PROVIDER,
                    15_000L,
                    15f,
                    locationListener,
                    Looper.getMainLooper(),
                )
            }
            lastLocation = locationManager.getLastKnownLocation(LocationManager.GPS_PROVIDER)
                ?: locationManager.getLastKnownLocation(LocationManager.NETWORK_PROVIDER)
        } catch (_: SecurityException) {
            // Si el usuario no otorgó GPS, continúa solo con BLE
        }

        startBleScan()
        scanning = true
        lastFlushMs = System.currentTimeMillis()
        lastAutoUploadMs = System.currentTimeMillis()
        lastUiTickMs = 0L
        mainHandler.removeCallbacks(ticker)
        mainHandler.post(ticker)
        publishUiState("Antena activa · guardando en disco cada 60 s")
    }

    @SuppressLint("MissingPermission")
    private fun startBleScan() {
        val scanner = bluetoothManager.adapter?.bluetoothLeScanner ?: return
        val mode = if (highAccuracyMode) ScanSettings.SCAN_MODE_LOW_LATENCY else ScanSettings.SCAN_MODE_BALANCED
        val settings = ScanSettings.Builder().setScanMode(mode).build()
        scanner.startScan(null, settings, scanCallback)
    }

    @SuppressLint("MissingPermission")
    private fun restartBleScan() {
        try {
            bluetoothManager.adapter?.bluetoothLeScanner?.stopScan(scanCallback)
        } catch (_: Exception) {
        }
        startBleScan()
    }

    @SuppressLint("MissingPermission")
    private fun stopCollecting() {
        if (scanning) {
            try {
                bluetoothManager.adapter?.bluetoothLeScanner?.stopScan(scanCallback)
            } catch (_: Exception) {
            }
            try {
                locationManager.removeUpdates(locationListener)
            } catch (_: Exception) {
            }
            scanning = false
            mainHandler.removeCallbacks(ticker)
            flushWindowToDisk()
            publishUiState("Antena detenida · ${store.countSavedRows()} resúmenes guardados")
        }
        try {
            activeGatt?.close()
            activeGatt = null
        } catch (_: Exception) {
        }
    }

    private fun flushWindowToDisk() {
        if (windowSamples.isEmpty()) return
        val loc = lastLocation
        val rows = windowSamples.values.map { b ->
            AggregatedSighting(
                timestampMs = b.lastTimestampMs,
                macHash = b.macHash,
                isRandomMac = b.isRandomMac,
                medianRssi = median(b.rssis),
                sampleCount = b.rssis.size,
                lat = loc?.latitude,
                lon = loc?.longitude,
                precisionGps = loc?.accuracy,
                battery = b.battery,
            )
        }
        windowSamples.clear()
        store.appendBatch(rows)
        val totalSaved = store.countSavedRows()
        _state.value = _state.value.copy(savedSummaryRows = totalSaved)
        updateNotification("Antena activa · ${liveDevices.size} disp. · $totalSaved resúmenes")
    }

    private fun publishUiState(overrideStatus: String? = null) {
        val loc = lastLocation
        val uiDevices = liveDevices.values
            .map { e ->
                DetectedBleDevice(
                    address = e.address,
                    macHash = e.macHash,
                    name = e.name,
                    rssi = e.rssi,
                    medianRssi = median(e.rollingRssi.toList()),
                    isLocallyAdministeredMac = e.isRandomMac,
                    seenCount = e.seenCount,
                    lastSeenEpochMs = e.lastSeenMs,
                    batteryLevel = e.battery,
                )
            }
            .sortedByDescending { it.medianRssi }
            .take(80) // Limitar lista renderizada para fluidez en calles muy densas

        _state.value = AntennaUiState(
            isScanning = scanning,
            statusText = overrideStatus ?: "Antena activa · ${liveDevices.size} disp. (${totalRawPackets} pkt)",
            devices = uiDevices,
            totalRawPackets = totalRawPackets,
            savedSummaryRows = store.countSavedRows(),
            lat = loc?.latitude,
            lon = loc?.longitude,
            precisionGps = loc?.accuracy,
            highAccuracyMode = highAccuracyMode,
        )
    }

    @SuppressLint("MissingPermission")
    private fun readBatteryLevel(address: String) {
        val target = rawDevices[address] ?: return
        _state.value = _state.value.copy(statusText = "Leyendo batería GATT…")
        activeGatt?.close()
        activeGatt = target.connectGatt(
            this,
            false,
            object : BluetoothGattCallback() {
                override fun onConnectionStateChange(gatt: BluetoothGatt, status: Int, newState: Int) {
                    if (newState == BluetoothProfile.STATE_CONNECTED) gatt.discoverServices()
                    else if (newState == BluetoothProfile.STATE_DISCONNECTED) gatt.close()
                }

                override fun onServicesDiscovered(gatt: BluetoothGatt, status: Int) {
                    val ch = gatt.getService(BATTERY_SERVICE_UUID)?.getCharacteristic(BATTERY_LEVEL_CHAR_UUID)
                    if (ch == null) {
                        mainHandler.post { _state.value = _state.value.copy(statusText = "No expone batería GATT.") }
                        gatt.disconnect()
                        return
                    }
                    gatt.readCharacteristic(ch)
                }

                @Deprecated("Android < 13")
                override fun onCharacteristicRead(gatt: BluetoothGatt, ch: BluetoothGattCharacteristic, status: Int) {
                    if (status == BluetoothGatt.GATT_SUCCESS && ch.uuid == BATTERY_LEVEL_CHAR_UUID) {
                        applyBattery(address, ch.getIntValue(BluetoothGattCharacteristic.FORMAT_UINT8, 0))
                    }
                    gatt.disconnect()
                }

                override fun onCharacteristicRead(gatt: BluetoothGatt, ch: BluetoothGattCharacteristic, value: ByteArray, status: Int) {
                    if (status == BluetoothGatt.GATT_SUCCESS && ch.uuid == BATTERY_LEVEL_CHAR_UUID && value.isNotEmpty()) {
                        applyBattery(address, value[0].toInt() and 0xFF)
                    }
                    gatt.disconnect()
                }
            },
        )
    }

    private fun applyBattery(address: String, level: Int) {
        liveDevices[address]?.battery = level
        dirtyUi = true
        mainHandler.post {
            _state.value = _state.value.copy(statusText = "Batería leída: $level%")
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(CHANNEL_ID, "Nexo Antena Móvil", NotificationManager.IMPORTANCE_LOW)
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    private fun buildNotification(text: String): Notification {
        val openIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("Nexo Antena Móvil")
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
            .setOngoing(true)
            .setContentIntent(openIntent)
            .build()
    }

    private fun triggerBackgroundUpload() {
        val prefs = getSharedPreferences(NexoApiClient.PREFS_NAME, Context.MODE_PRIVATE)
        if (prefs.getString("token", "").isNullOrBlank()) return
        val pending = store.readPendingForUpload()
        if (pending.isEmpty()) return

        uploadingNow = true
        uploadExecutor.execute {
            try {
                val res = NexoApiClient.uploadAllWithAutoRefresh(this, pending)
                if (res.ok) {
                    store.clear()
                    val okCount = res.body?.optInt("aceptados") ?: 0
                    val pts = res.body?.optInt("puntos_ganados") ?: 0
                    mainHandler.post {
                        _state.value = _state.value.copy(
                            savedSummaryRows = 0,
                            statusText = "Auto-subida OK: $okCount lecturas (+$pts pts)",
                        )
                        updateNotification("Antena activa · subida OK (+$pts pts)")
                    }
                }
            } finally {
                uploadingNow = false
            }
        }
    }

    private fun updateNotification(text: String) {
        val nm = getSystemService(NotificationManager::class.java)
        nm.notify(NOTIFICATION_ID, buildNotification(text))
    }

    companion object {
        const val ACTION_START = "com.nexo.blepoc.START"
        const val ACTION_STOP = "com.nexo.blepoc.STOP"
        const val ACTION_SET_HIGH_ACCURACY = "com.nexo.blepoc.HIGH_ACC"
        const val ACTION_READ_BATTERY = "com.nexo.blepoc.READ_BAT"
        const val ACTION_CLEAR_STORE = "com.nexo.blepoc.CLEAR"
        const val EXTRA_HIGH_ACCURACY = "high_accuracy"
        const val EXTRA_DEVICE_ADDRESS = "device_address"

        private const val CHANNEL_ID = "nexo_antenna_channel"
        private const val NOTIFICATION_ID = 1001
        private const val UI_THROTTLE_MS = 1000L
        private const val FLUSH_INTERVAL_MS = 60_000L

        private val BATTERY_SERVICE_UUID = UUID.fromString("0000180f-0000-1000-8000-00805f9b34fb")
        private val BATTERY_LEVEL_CHAR_UUID = UUID.fromString("00002a19-0000-1000-8000-00805f9b34fb")

        private val _state = MutableStateFlow(AntennaUiState())
        val state: StateFlow<AntennaUiState> = _state.asStateFlow()

        fun sha256Short(input: String): String {
            val digest = MessageDigest.getInstance("SHA-256").digest(input.lowercase().toByteArray())
            return digest.joinToString("") { "%02x".format(it) }.take(16)
        }

        fun isRandomMac(address: String): Boolean {
            val firstByteHex = address.split(":").firstOrNull() ?: return false
            val firstByte = firstByteHex.toIntOrNull(16) ?: return false
            return (firstByte and 0x02) != 0
        }

        fun median(values: List<Int>): Int {
            if (values.isEmpty()) return -100
            val s = values.sorted()
            val mid = s.size / 2
            return if (s.size % 2 == 0) (s[mid - 1] + s[mid]) / 2 else s[mid]
        }

        fun rssiToDistanceMeters(rssi: Int, txPower1m: Float, pathLossN: Float): Float {
            val exp = (txPower1m - rssi.toFloat()) / (10f * pathLossN)
            return (10.0.pow(exp.toDouble())).toFloat().coerceIn(0.5f, 150f)
        }
    }
}
