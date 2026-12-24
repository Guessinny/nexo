package com.nexo.blepoc.ble

import android.annotation.SuppressLint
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
import android.os.Handler
import android.os.Looper
import java.security.MessageDigest
import java.util.UUID
import kotlin.math.pow

data class DetectedBleDevice(
    val address: String,
    val macHash: String,
    val name: String,
    val rssi: Int,
    val isLocallyAdministeredMac: Boolean,
    val seenCount: Int,
    val lastSeenEpochMs: Long,
    val batteryLevel: Int? = null,
    val rawDevice: BluetoothDevice,
)

/**
 * Escáner BLE de campo para el Sprint 4 de Nexo.
 * Permite validar en teléfonos reales:
 *  - Proporción de MACs estables vs. aleatorias (bit 0x02 del primer byte)
 *  - Conversión RSSI -> distancia con TxPower y factor ambiental n calibrables
 *  - Lectura GATT de batería (0x180F / 0x2A19)
 *  - Exportación CSV de muestras para análisis posterior
 */
class BleFieldScanner(
    private val context: Context,
    private val onDevicesUpdated: (List<DetectedBleDevice>) -> Unit,
    private val onStatusChanged: (String) -> Unit,
) {
    private val bluetoothManager =
        context.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
    private val bluetoothAdapter = bluetoothManager.adapter
    private val mainHandler = Handler(Looper.getMainLooper())

    private val devices = LinkedHashMap<String, DetectedBleDevice>()
    private val csvLog = mutableListOf("timestamp_ms,mac_hash,name,rssi,is_random_mac,battery")
    private var scanning = false
    private var activeGatt: BluetoothGatt? = null

    val isScanning: Boolean
        get() = scanning

    private val scanCallback = object : ScanCallback() {
        @SuppressLint("MissingPermission")
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val device = result.device ?: return
            val address = device.address ?: return
            val now = System.currentTimeMillis()
            val prev = devices[address]
            val name = result.scanRecord?.deviceName ?: try {
                device.name
            } catch (_: SecurityException) {
                null
            } ?: "(Sin nombre)"

            val item = DetectedBleDevice(
                address = address,
                macHash = sha256Short(address),
                name = name,
                rssi = result.rssi,
                isLocallyAdministeredMac = isRandomMac(address),
                seenCount = (prev?.seenCount ?: 0) + 1,
                lastSeenEpochMs = now,
                batteryLevel = prev?.batteryLevel,
                rawDevice = device,
            )
            devices[address] = item

            // Guardar hasta 3,000 filas de registro de campo
            if (csvLog.size < 3001) {
                val safeName = name.replace(",", " ")
                csvLog.add("$now,${item.macHash},$safeName,${item.rssi},${item.isLocallyAdministeredMac},${item.batteryLevel ?: ""}")
            }

            mainHandler.post {
                onDevicesUpdated(devices.values.sortedByDescending { it.rssi })
            }
        }

        override fun onScanFailed(errorCode: Int) {
            scanning = false
            mainHandler.post {
                onStatusChanged("Error de escaneo BLE (código $errorCode)")
            }
        }
    }

    @SuppressLint("MissingPermission")
    fun startScan() {
        val adapter = bluetoothAdapter
        if (adapter == null || !adapter.isEnabled) {
            onStatusChanged("Activa el Bluetooth del teléfono antes de escanear.")
            return
        }
        val scanner = adapter.bluetoothLeScanner
        if (scanner == null) {
            onStatusChanged("Este dispositivo no expone escáner BLE.")
            return
        }
        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .build()
        scanner.startScan(null, settings, scanCallback)
        scanning = true
        onStatusChanged("Escaneando señales BLE cercanas…")
    }

    @SuppressLint("MissingPermission")
    fun stopScan() {
        if (!scanning) return
        try {
            bluetoothAdapter?.bluetoothLeScanner?.stopScan(scanCallback)
        } catch (_: Exception) {
        }
        scanning = false
        onStatusChanged("Escaneo detenido (${devices.size} dispositivos detectados).")
    }

    @SuppressLint("MissingPermission")
    fun readBatteryLevel(target: DetectedBleDevice) {
        onStatusChanged("Leyendo batería GATT de ${target.name}…")
        activeGatt?.close()
        activeGatt = target.rawDevice.connectGatt(
            context,
            false,
            object : BluetoothGattCallback() {
                override fun onConnectionStateChange(gatt: BluetoothGatt, status: Int, newState: Int) {
                    if (newState == BluetoothProfile.STATE_CONNECTED) {
                        gatt.discoverServices()
                    } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                        gatt.close()
                    }
                }

                override fun onServicesDiscovered(gatt: BluetoothGatt, status: Int) {
                    val batteryService = gatt.getService(BATTERY_SERVICE_UUID)
                    val batteryChar = batteryService?.getCharacteristic(BATTERY_LEVEL_CHAR_UUID)
                    if (batteryChar == null) {
                        mainHandler.post {
                            onStatusChanged("${target.name} no expone servicio de batería GATT.")
                        }
                        gatt.disconnect()
                        return
                    }
                    gatt.readCharacteristic(batteryChar)
                }

                @Deprecated("Compatibilidad Android < 13")
                override fun onCharacteristicRead(
                    gatt: BluetoothGatt,
                    characteristic: BluetoothGattCharacteristic,
                    status: Int,
                ) {
                    if (status == BluetoothGatt.GATT_SUCCESS && characteristic.uuid == BATTERY_LEVEL_CHAR_UUID) {
                        val level = characteristic.getIntValue(BluetoothGattCharacteristic.FORMAT_UINT8, 0)
                        updateBattery(target.address, level)
                    }
                    gatt.disconnect()
                }

                override fun onCharacteristicRead(
                    gatt: BluetoothGatt,
                    characteristic: BluetoothGattCharacteristic,
                    value: ByteArray,
                    status: Int,
                ) {
                    if (status == BluetoothGatt.GATT_SUCCESS &&
                        characteristic.uuid == BATTERY_LEVEL_CHAR_UUID &&
                        value.isNotEmpty()
                    ) {
                        val level = value[0].toInt() and 0xFF
                        updateBattery(target.address, level)
                    }
                    gatt.disconnect()
                }
            },
        )
    }

    private fun updateBattery(address: String, level: Int) {
        val prev = devices[address] ?: return
        devices[address] = prev.copy(batteryLevel = level)
        mainHandler.post {
            onDevicesUpdated(devices.values.sortedByDescending { it.rssi })
            onStatusChanged("Batería de ${prev.name}: $level%")
        }
    }

    fun exportCsv(): String = csvLog.joinToString("\n")

    fun cleanup() {
        stopScan()
        try {
            activeGatt?.close()
        } catch (_: Exception) {
        }
    }

    companion object {
        private val BATTERY_SERVICE_UUID = UUID.fromString("0000180f-0000-1000-8000-00805f9b34fb")
        private val BATTERY_LEVEL_CHAR_UUID = UUID.fromString("00002a19-0000-1000-8000-00805f9b34fb")

        fun sha256Short(input: String): String {
            val digest = MessageDigest.getInstance("SHA-256").digest(input.lowercase().toByteArray())
            return digest.joinToString("") { "%02x".format(it) }.take(16)
        }

        /** Heurística IEEE: si el bit 0x02 del primer byte está activo, suele ser MAC aleatoria/privada. */
        fun isRandomMac(address: String): Boolean {
            val firstByteHex = address.split(":").firstOrNull() ?: return false
            val firstByte = firstByteHex.toIntOrNull(16) ?: return false
            return (firstByte and 0x02) != 0
        }

        fun rssiToDistanceMeters(rssi: Int, txPower1m: Float, pathLossN: Float): Float {
            val exp = (txPower1m - rssi.toFloat()) / (10f * pathLossN)
            return (10.0.pow(exp.toDouble())).toFloat().coerceIn(0.5f, 150f)
        }
    }
}
