package com.nexo.blepoc

import android.Manifest
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.LocationManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import com.nexo.blepoc.ble.DetectedBleDevice
import com.nexo.blepoc.ble.FieldStore
import com.nexo.blepoc.ble.NexoAntennaService
import com.nexo.blepoc.net.CloudDevice
import com.nexo.blepoc.net.NexoApiClient
import com.nexo.blepoc.ui.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContent {
            NexoTheme {
                val context = LocalContext.current
                val prefs = remember { context.getSharedPreferences(NexoApiClient.PREFS_NAME, Context.MODE_PRIVATE) }
                var privacyAccepted by remember { mutableStateOf(prefs.getBoolean("privacy_accepted", false)) }

                if (!privacyAccepted) {
                    PrivacyConsentScreen(
                        onAccept = {
                            prefs.edit().putBoolean("privacy_accepted", true).apply()
                            privacyAccepted = true
                        },
                    )
                    return@NexoTheme
                }

                val state by NexoAntennaService.state.collectAsState()
                var selectedTab by remember { mutableIntStateOf(0) }
                var selectedAddress by remember { mutableStateOf<String?>(null) }
                var prefillAlias by remember { mutableStateOf("") }
                var prefillMacHash by remember { mutableStateOf("") }
                var prefillBattery by remember { mutableStateOf<Int?>(null) }
                var txPower by remember { mutableFloatStateOf(-59f) }
                var pathLossN by remember { mutableFloatStateOf(2.2f) }
                var showClearDialog by remember { mutableStateOf(false) }
                var showBtOffDialog by remember { mutableStateOf(false) }
                var showGpsOffDialog by remember { mutableStateOf(false) }

                // LOW_LATENCY continuo solo en Radar Hot/Cold; en el resto aplica duty cycling inteligente
                LaunchedEffect(selectedTab) {
                    sendServiceAction(context, NexoAntennaService.ACTION_SET_HIGH_ACCURACY) {
                        putExtra(NexoAntennaService.EXTRA_HIGH_ACCURACY, selectedTab == 1)
                    }
                }

                val requiredPermissions = remember {
                    buildList {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                            add(Manifest.permission.BLUETOOTH_SCAN)
                            add(Manifest.permission.BLUETOOTH_CONNECT)
                        }
                        add(Manifest.permission.ACCESS_FINE_LOCATION)
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            add(Manifest.permission.POST_NOTIFICATIONS)
                        }
                    }.toTypedArray()
                }

                val btEnableLauncher = rememberLauncherForActivityResult(
                    ActivityResultContracts.StartActivityForResult()
                ) {
                    if (isBluetoothEnabled(context)) {
                        if (!isLocationEnabled(context)) showGpsOffDialog = true
                        else startAntennaService(context)
                    }
                }

                val permissionLauncher = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestMultiplePermissions()
                ) { grants ->
                    val bleOk = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                        grants[Manifest.permission.BLUETOOTH_SCAN] == true &&
                            grants[Manifest.permission.BLUETOOTH_CONNECT] == true
                    } else true
                    val locOk = grants[Manifest.permission.ACCESS_FINE_LOCATION] == true
                    if (bleOk && locOk) {
                        when {
                            !isBluetoothEnabled(context) -> showBtOffDialog = true
                            !isLocationEnabled(context) -> showGpsOffDialog = true
                            else -> startAntennaService(context)
                        }
                    }
                }

                fun toggleScan() {
                    if (state.isScanning) {
                        sendServiceAction(context, NexoAntennaService.ACTION_STOP)
                        return
                    }
                    val coreGranted = requiredPermissions
                        .filter { it != Manifest.permission.POST_NOTIFICATIONS }
                        .all { ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED }
                    if (!coreGranted) {
                        permissionLauncher.launch(requiredPermissions)
                        return
                    }
                    when {
                        !isBluetoothEnabled(context) -> showBtOffDialog = true
                        !isLocationEnabled(context) -> showGpsOffDialog = true
                        else -> startAntennaService(context)
                    }
                }

                fun exportCsvFile() {
                    val file = FieldStore(context).getExportFile()
                    val uri = FileProvider.getUriForFile(
                        context,
                        "${context.packageName}.fileprovider",
                        file,
                    )
                    val sendIntent = Intent(Intent.ACTION_SEND).apply {
                        type = "text/csv"
                        putExtra(Intent.EXTRA_STREAM, uri)
                        putExtra(Intent.EXTRA_SUBJECT, "Nexo Field v0.6 (${state.savedSummaryRows} resúmenes)")
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }
                    context.startActivity(Intent.createChooser(sendIntent, "Compartir archivo CSV"))
                }

                if (showBtOffDialog) {
                    AlertDialog(
                        onDismissRequest = { showBtOffDialog = false },
                        title = { Text("Bluetooth apagado") },
                        text = { Text("Tu Bluetooth está apagado. Actívalo para que Nexo pueda detectar dispositivos cercanos y aportar a la red.") },
                        confirmButton = {
                            Button(
                                onClick = {
                                    showBtOffDialog = false
                                    try {
                                        btEnableLauncher.launch(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE))
                                    } catch (_: Exception) {
                                        context.startActivity(Intent(Settings.ACTION_BLUETOOTH_SETTINGS))
                                    }
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = NexoTeal),
                            ) { Text("Activar Bluetooth", color = NexoNavy, fontWeight = FontWeight.Bold) }
                        },
                        dismissButton = {
                            TextButton(onClick = { showBtOffDialog = false }) { Text("Cancelar") }
                        },
                    )
                }

                if (showGpsOffDialog) {
                    AlertDialog(
                        onDismissRequest = { showGpsOffDialog = false },
                        title = { Text("Ubicación (GPS) apagada") },
                        text = { Text("Activa la Ubicación del teléfono para registrar coordenadas válidas y ajustar automáticamente el ahorro de batería según tu velocidad.") },
                        confirmButton = {
                            Button(
                                onClick = {
                                    showGpsOffDialog = false
                                    context.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS))
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = NexoTeal),
                            ) { Text("Abrir Ubicación", color = NexoNavy, fontWeight = FontWeight.Bold) }
                        },
                        dismissButton = {
                            TextButton(onClick = {
                                showGpsOffDialog = false
                                startAntennaService(context)
                            }) { Text("Continuar igual") }
                        },
                    )
                }

                if (showClearDialog) {
                    AlertDialog(
                        onDismissRequest = { showClearDialog = false },
                        title = { Text("¿Limpiar buffer guardado?") },
                        text = { Text("Se borrarán los ${state.savedSummaryRows} resúmenes locales. Asegúrate de haber subido o exportado el CSV antes.") },
                        confirmButton = {
                            TextButton(onClick = {
                                sendServiceAction(context, NexoAntennaService.ACTION_CLEAR_STORE)
                                showClearDialog = false
                            }) { Text("Limpiar", color = NexoCoral) }
                        },
                        dismissButton = {
                            TextButton(onClick = { showClearDialog = false }) { Text("Cancelar") }
                        },
                    )
                }

                Scaffold(
                    containerColor = NexoNavy,
                    bottomBar = {
                        NavigationBar(containerColor = NexoNavyCard) {
                            NavigationBarItem(
                                selected = selectedTab == 0,
                                onClick = { selectedTab = 0 },
                                label = { Text("Antena") },
                                icon = { Text("📡") },
                            )
                            NavigationBarItem(
                                selected = selectedTab == 1,
                                onClick = { selectedTab = 1 },
                                label = { Text("Hot/Cold") },
                                icon = { Text("🎯") },
                            )
                            NavigationBarItem(
                                selected = selectedTab == 2,
                                onClick = { selectedTab = 2 },
                                label = { Text("Equipos") },
                                icon = { Text("🔒") },
                            )
                            NavigationBarItem(
                                selected = selectedTab == 3,
                                onClick = { selectedTab = 3 },
                                label = { Text("Nube") },
                                icon = { Text("☁️") },
                            )
                        }
                    },
                ) { innerPadding ->
                    Column(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(innerPadding)
                            .padding(16.dp),
                    ) {
                        Row(
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text("nexo · v0.6", fontSize = 21.sp, fontWeight = FontWeight.Bold, color = NexoText)
                            val gpsBadge = state.precisionGps?.let { "GPS ±${"%.0f".format(it)}m" } ?: "GPS esperando"
                            Text(
                                gpsBadge,
                                fontSize = 11.sp,
                                color = if ((state.precisionGps ?: 99f) <= 20f) NexoTeal else NexoAmber,
                            )
                        }
                        Text(state.statusText, fontSize = 12.sp, color = NexoMuted)
                        Spacer(Modifier.height(10.dp))

                        when (selectedTab) {
                            0 -> ScannerTab(
                                devices = state.devices,
                                isScanning = state.isScanning,
                                savedRows = state.savedSummaryRows,
                                totalRaw = state.totalRawPackets,
                                powerProfile = state.powerProfile,
                                phoneBatteryPct = state.phoneBatteryPct,
                                txPower = txPower,
                                pathLossN = pathLossN,
                                onToggleScan = ::toggleScan,
                                onExportCsv = ::exportCsvFile,
                                onClear = { showClearDialog = true },
                                onReadBattery = { dev ->
                                    sendServiceAction(context, NexoAntennaService.ACTION_READ_BATTERY) {
                                        putExtra(NexoAntennaService.EXTRA_DEVICE_ADDRESS, dev.address)
                                    }
                                },
                                onRegisterDevice = { dev ->
                                    prefillAlias = if (dev.name != "(Sin nombre)") dev.name else ""
                                    prefillMacHash = dev.macHash
                                    prefillBattery = dev.batteryLevel
                                    selectedTab = 2
                                },
                                onOpenRadar = {
                                    selectedAddress = it.address
                                    selectedTab = 1
                                },
                            )
                            1 -> HotColdTab(
                                target = state.devices.find { it.address == selectedAddress } ?: state.devices.firstOrNull(),
                                txPower = txPower,
                                pathLossN = pathLossN,
                                onTxPowerChange = { txPower = it },
                                onPathLossChange = { pathLossN = it },
                            )
                            2 -> DevicesTab(
                                scannedDevices = state.devices,
                                prefillAlias = prefillAlias,
                                prefillMacHash = prefillMacHash,
                                prefillBattery = prefillBattery,
                            )
                            3 -> CloudSyncTab(
                                savedRows = state.savedSummaryRows,
                                onUploadedAndCleared = {
                                    sendServiceAction(context, NexoAntennaService.ACTION_CLEAR_STORE)
                                },
                            )
                        }
                    }
                }
            }
        }
    }
}

private fun isBluetoothEnabled(context: Context): Boolean {
    val bm = context.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
    return bm.adapter?.isEnabled == true
}

private fun isLocationEnabled(context: Context): Boolean {
    val lm = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
    return lm.isProviderEnabled(LocationManager.GPS_PROVIDER) || lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
}

private fun startAntennaService(context: Context) {
    val intent = Intent(context, NexoAntennaService::class.java).apply {
        action = NexoAntennaService.ACTION_START
    }
    ContextCompat.startForegroundService(context, intent)
}

private fun sendServiceAction(context: Context, action: String, extras: Intent.() -> Unit = {}) {
    val intent = Intent(context, NexoAntennaService::class.java).apply {
        this.action = action
        extras()
    }
    context.startService(intent)
}

@Composable
private fun PrivacyConsentScreen(onAccept: () -> Unit) {
    Surface(color = NexoNavy, modifier = Modifier.fillMaxSize()) {
        Column(
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.Start,
            modifier = Modifier
                .fillMaxSize()
                .padding(24.dp),
        ) {
            Text("nexo", fontSize = 32.sp, fontWeight = FontWeight.Bold, color = NexoTeal)
            Spacer(Modifier.height(6.dp))
            Text("Tu Privacidad, Nuestra Prioridad", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = NexoText)
            Spacer(Modifier.height(14.dp))
            Surface(color = NexoNavyCard, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Gracias por apoyar el piloto cerrado de Nexo. Antes de comenzar:", fontSize = 13.sp, color = NexoText)
                    Text("• Solo se envía mac_hash anónimo, señal RSSI, coordenadas GPS y hora.", fontSize = 13.sp, color = NexoMuted)
                    Text("• Nunca se guardan nombres personales ni nombres Bluetooth de terceros.", fontSize = 13.sp, color = NexoMuted)
                    Text("• Los datos locales se borran del teléfono tras confirmarse la subida.", fontSize = 13.sp, color = NexoMuted)
                    Text("• El escaneo se adapta a tu movimiento para cuidar tu batería.", fontSize = 13.sp, color = NexoMuted)
                }
            }
            Spacer(Modifier.height(20.dp))
            Button(
                onClick = onAccept,
                colors = ButtonDefaults.buttonColors(containerColor = NexoTeal),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text("Aceptar y continuar", fontWeight = FontWeight.Bold, color = NexoNavy)
            }
        }
    }
}

@Composable
private fun ScannerTab(
    devices: List<DetectedBleDevice>,
    isScanning: Boolean,
    savedRows: Int,
    totalRaw: Long,
    powerProfile: String,
    phoneBatteryPct: Int,
    txPower: Float,
    pathLossN: Float,
    onToggleScan: () -> Unit,
    onExportCsv: () -> Unit,
    onClear: () -> Unit,
    onReadBattery: (DetectedBleDevice) -> Unit,
    onRegisterDevice: (DetectedBleDevice) -> Unit,
    onOpenRadar: (DetectedBleDevice) -> Unit,
) {
    val stableCount = devices.count { !it.isLocallyAdministeredMac }
    val randomCount = devices.count { it.isLocallyAdministeredMac }

    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
        Button(
            onClick = onToggleScan,
            colors = ButtonDefaults.buttonColors(containerColor = if (isScanning) NexoCoral else NexoTeal),
            modifier = Modifier.weight(1f),
        ) {
            Text(
                if (isScanning) "Detener" else "Iniciar Antena",
                fontWeight = FontWeight.Bold,
                color = if (isScanning) NexoText else NexoNavy,
            )
        }
        OutlinedButton(onClick = onExportCsv, enabled = savedRows > 0) { Text("CSV") }
        OutlinedButton(onClick = onClear, enabled = savedRows > 0 || totalRaw > 0) { Text("Limpiar") }
    }

    Spacer(Modifier.height(8.dp))
    Surface(color = NexoNavySoft, shape = RoundedCornerShape(8.dp), modifier = Modifier.fillMaxWidth()) {
        Row(
            horizontalArrangement = Arrangement.SpaceBetween,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
        ) {
            Text("Modo energía: $powerProfile", fontSize = 11.sp, color = NexoTeal, fontWeight = FontWeight.SemiBold)
            Text("Batería móvil: $phoneBatteryPct%", fontSize = 11.sp, color = NexoMuted)
        }
    }

    Spacer(Modifier.height(8.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
        StatChip("En disco", "$savedRows", NexoTeal, Modifier.weight(1f))
        StatChip("Estables", "$stableCount", NexoText, Modifier.weight(1f))
        StatChip("Rotativas", "$randomCount", NexoAmber, Modifier.weight(1f))
    }

    Spacer(Modifier.height(10.dp))
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(devices, key = { it.address }) { dev ->
            val dist = NexoAntennaService.rssiToDistanceMeters(dev.medianRssi, txPower, pathLossN)
            Surface(
                color = NexoNavyCard,
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onOpenRadar(dev) },
            ) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Row(
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(dev.name, fontWeight = FontWeight.SemiBold, color = NexoText)
                        Text(
                            if (dev.isLocallyAdministeredMac) "MAC rotativa" else "MAC estable",
                            fontSize = 11.sp,
                            color = if (dev.isLocallyAdministeredMac) NexoAmber else NexoTeal,
                        )
                    }
                    Text(
                        "hash: ${dev.macHash} · med ${dev.medianRssi} dBm · ~${"%.1f".format(dist)} m · ${dev.seenCount}x",
                        fontSize = 12.sp,
                        fontFamily = FontFamily.Monospace,
                        color = NexoMuted,
                    )
                    Spacer(Modifier.height(4.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "Bat: ${dev.batteryLevel?.let { "$it%" } ?: "—"}",
                            fontSize = 12.sp,
                            color = NexoText,
                            modifier = Modifier.weight(1f),
                        )
                        TextButton(onClick = { onRegisterDevice(dev) }) { Text("+ Registrar") }
                        TextButton(onClick = { onReadBattery(dev) }) { Text("GATT") }
                        TextButton(onClick = { onOpenRadar(dev) }) { Text("Radar") }
                    }
                }
            }
        }
    }
}

@Composable
private fun HotColdTab(
    target: DetectedBleDevice?,
    txPower: Float,
    pathLossN: Float,
    onTxPowerChange: (Float) -> Unit,
    onPathLossChange: (Float) -> Unit,
) {
    if (target == null) {
        Text("Primero inicia la Antena y selecciona un dispositivo en la pestaña Antena.", color = NexoMuted)
        return
    }
    val smoothRssi = target.medianRssi
    val dist = NexoAntennaService.rssiToDistanceMeters(smoothRssi, txPower, pathLossN)
    val label = when {
        smoothRssi >= -62 -> "CALIENTE (Muy cerca)"
        smoothRssi >= -76 -> "TIBIO (Acercándote)"
        else -> "FRÍO (Lejos)"
    }
    val color = when {
        smoothRssi >= -62 -> NexoTeal
        smoothRssi >= -76 -> NexoAmber
        else -> NexoCold
    }

    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
        Text(target.name, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = NexoText)
        Text("Mediana 5 muestras · hash: ${target.macHash}", fontSize = 12.sp, color = NexoMuted, fontFamily = FontFamily.Monospace)
        Spacer(Modifier.height(22.dp))

        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .size(200.dp)
                .clip(CircleShape)
                .background(color.copy(alpha = 0.18f)),
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text("$smoothRssi dBm", fontSize = 28.sp, fontWeight = FontWeight.Bold, color = color)
                Text("Aprox. ${"%.1f".format(dist)} m", fontSize = 16.sp, color = NexoText)
                Text(label, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = color)
            }
        }

        Spacer(Modifier.height(16.dp))
        Text("Modo Radar activo (baja latencia).", color = NexoTeal, fontSize = 12.sp)
        Spacer(Modifier.height(16.dp))

        Surface(color = NexoNavyCard, shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(14.dp)) {
                Text("Calibración de campo", fontWeight = FontWeight.SemiBold, color = NexoText)
                Spacer(Modifier.height(8.dp))
                Text("TxPower a 1 m: ${txPower.toInt()} dBm", fontSize = 12.sp, color = NexoMuted)
                Slider(value = txPower, onValueChange = onTxPowerChange, valueRange = -75f..-45f)
                Text("Factor ambiental n: ${"%.1f".format(pathLossN)}", fontSize = 12.sp, color = NexoMuted)
                Slider(value = pathLossN, onValueChange = onPathLossChange, valueRange = 1.6f..4.0f)
            }
        }
    }
}

private data class SearchMapData(
    val alias: String,
    val centerLat: Double,
    val centerLon: Double,
    val radiusMeters: Double,
    val points: List<Pair<Double, Double>>,
)

private fun buildLeafletMapHtml(data: SearchMapData): String {
    val ptsJson = data.points.joinToString(",") { "[${it.first},${it.second}]" }
    return """
        <!DOCTYPE html>
        <html>
        <head>
          <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
          <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
          <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
          <style>
            html, body, #map { margin: 0; padding: 0; width: 100%; height: 100%; background: #0B132B; }
            .leaflet-tile-pane { filter: invert(100%) hue-rotate(180deg) brightness(92%) contrast(92%) saturate(75%); }
          </style>
        </head>
        <body>
          <div id="map"></div>
          <script>
            var center = [${data.centerLat}, ${data.centerLon}];
            var pts = [$ptsJson];
            var map = L.map('map', { zoomControl: true }).setView(center, 16);
            L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19 }).addTo(map);
            L.circle(center, {
              radius: ${data.radiusMeters},
              color: '#00C2A8',
              fillColor: '#00C2A8',
              fillOpacity: 0.18,
              weight: 2
            }).addTo(map);
            if (pts.length > 1) {
              L.polyline(pts, { color: '#00C2A8', weight: 3, dashArray: '6,6' }).addTo(map);
            }
            pts.forEach(function(p, idx) {
              var isLast = (idx === pts.length - 1);
              L.circleMarker(p, {
                radius: isLast ? 8 : 5,
                color: '#FFFFFF',
                weight: 2,
                fillColor: isLast ? '#00C2A8' : '#38BDF8',
                fillOpacity: 1
              }).addTo(map).bindTooltip('#' + (idx + 1));
            });
            if (pts.length > 1) {
              map.fitBounds(pts, { padding: [28, 28], maxZoom: 17 });
            }
          </script>
        </body>
        </html>
    """.trimIndent()
}

@Composable
private fun DevicesTab(
    scannedDevices: List<DetectedBleDevice>,
    prefillAlias: String,
    prefillMacHash: String,
    prefillBattery: Int?,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current

    var alias by remember(prefillAlias) { mutableStateOf(prefillAlias) }
    var macHash by remember(prefillMacHash) { mutableStateOf(prefillMacHash) }
    var cloudDevices by remember { mutableStateOf<List<CloudDevice>>(emptyList()) }
    var puntos by remember { mutableStateOf<Int?>(null) }
    var activeChallengeDeviceId by remember { mutableStateOf<String?>(null) }
    var activeChallengeCode by remember { mutableStateOf<String?>(null) }
    var searchMapData by remember { mutableStateOf<SearchMapData?>(null) }
    var statusMsg by remember { mutableStateOf("Pulsa 'Actualizar' o registra un equipo desde Antena.") }
    var busy by remember { mutableStateOf(false) }

    fun refreshCloudDevices() {
        busy = true
        scope.launch {
            val res = withContext(Dispatchers.IO) { NexoApiClient.getUsuario(context) }
            if (res.ok) {
                cloudDevices = NexoApiClient.parseCloudDevices(res.body)
                puntos = res.body?.optInt("puntos_actuales")
                statusMsg = "✓ ${cloudDevices.size} equipo(s) cargados · ${puntos ?: 0} pts."
            } else {
                statusMsg = res.message
            }
            busy = false
        }
    }

    LaunchedEffect(Unit) { refreshCloudDevices() }

    Column(
        verticalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState()),
    ) {
        Surface(color = NexoNavyCard, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Registrar dispositivo", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = NexoText)
                    puntos?.let { Text("$it pts", color = NexoTeal, fontWeight = FontWeight.Bold, fontSize = 13.sp) }
                }
                OutlinedTextField(value = alias, onValueChange = { alias = it }, label = { Text("Alias (ej. Audífonos Shokz)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(value = macHash, onValueChange = { macHash = it }, label = { Text("mac_hash (16 caracteres)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    Button(
                        enabled = !busy && alias.trim().length >= 2 && macHash.trim().length >= 8,
                        colors = ButtonDefaults.buttonColors(containerColor = NexoTeal),
                        modifier = Modifier.weight(1f),
                        onClick = {
                            busy = true
                            scope.launch {
                                val res = withContext(Dispatchers.IO) {
                                    NexoApiClient.createDevice(context, alias, macHash, prefillBattery)
                                }
                                if (res.ok) {
                                    statusMsg = "✓ Equipo registrado en la nube. Ahora puedes verificarlo."
                                    alias = ""
                                    macHash = ""
                                    refreshCloudDevices()
                                } else {
                                    statusMsg = res.message
                                    busy = false
                                }
                            }
                        },
                    ) { Text("Guardar en nube", color = NexoNavy, fontWeight = FontWeight.Bold) }
                    OutlinedButton(enabled = !busy, onClick = { refreshCloudDevices() }) { Text("Actualizar") }
                }
                Text(statusMsg, fontSize = 12.sp, color = if (statusMsg.startsWith("✓")) NexoTeal else NexoMuted)
            }
        }

        if (activeChallengeCode != null && activeChallengeDeviceId != null) {
            val code = activeChallengeCode!!
            val detectedMatch = scannedDevices.any { it.name.equals(code, ignoreCase = true) }
            Surface(color = NexoNavySoft, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Desafío-Respuesta (Servidor)", fontWeight = FontWeight.Bold, color = NexoText)
                    Text("Renombra tu dispositivo Bluetooth temporalmente a:", fontSize = 12.sp, color = NexoMuted)
                    Text(code, fontSize = 24.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace, color = NexoTeal)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { clipboard.setText(AnnotatedString(code)) }) { Text("Copiar") }
                        Button(
                            enabled = !busy,
                            colors = ButtonDefaults.buttonColors(containerColor = NexoTeal),
                            onClick = {
                                busy = true
                                scope.launch {
                                    val devId = activeChallengeDeviceId!!
                                    val nameToSend = if (detectedMatch) code else scannedDevices.find { it.name.contains(code, ignoreCase = true) }?.name ?: code
                                    val res = withContext(Dispatchers.IO) {
                                        NexoApiClient.verifyChallenge(context, devId, nameToSend)
                                    }
                                    if (res.ok) {
                                        statusMsg = "✓ ¡Propiedad verificada y actualizada en el Monitor!"
                                        activeChallengeCode = null
                                        activeChallengeDeviceId = null
                                        refreshCloudDevices()
                                    } else {
                                        statusMsg = res.message
                                        busy = false
                                    }
                                }
                            },
                        ) { Text(if (detectedMatch) "Verificar (detectado ✓)" else "Confirmar verificación", color = NexoNavy) }
                    }
                    Text(
                        if (detectedMatch) "✓ El escáner detectó '$code' cerca." else "Escaneando… pulsa 'Confirmar' cuando ya esté renombrado.",
                        fontSize = 11.sp,
                        color = if (detectedMatch) NexoTeal else NexoAmber,
                    )
                }
            }
        }

        searchMapData?.let { mapInfo ->
            Surface(color = NexoNavyCard, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("Mapa de hallazgo · ${mapInfo.alias}", fontWeight = FontWeight.Bold, color = NexoTeal, fontSize = 14.sp)
                            Text(
                                "${mapInfo.points.size} pt(s) FIFO · Área ±${"%.1f".format(mapInfo.radiusMeters)} m",
                                fontSize = 11.sp,
                                color = NexoMuted,
                            )
                        }
                        TextButton(onClick = { searchMapData = null }) { Text("Cerrar", color = NexoMuted) }
                    }
                    val html = remember(mapInfo) { buildLeafletMapHtml(mapInfo) }
                    AndroidView(
                        factory = { ctx ->
                            WebView(ctx).apply {
                                settings.javaScriptEnabled = true
                                settings.domStorageEnabled = true
                                webViewClient = WebViewClient()
                            }
                        },
                        update = { wv ->
                            wv.loadDataWithBaseURL(
                                NexoApiClient.DEFAULT_BASE_URL,
                                html,
                                "text/html",
                                "UTF-8",
                                null,
                            )
                        },
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(250.dp)
                            .clip(RoundedCornerShape(10.dp)),
                    )
                }
            }
        }

        cloudDevices.forEach { dev ->
            Surface(color = NexoNavyCard, shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(dev.alias, fontWeight = FontWeight.SemiBold, color = NexoText)
                        Text(
                            if (dev.isVerified) "Verificado ✓" else "Pendiente",
                            fontSize = 11.sp,
                            color = if (dev.isVerified) NexoTeal else NexoAmber,
                        )
                    }
                    Text("hash: ${dev.macHash} · bat: ${dev.batteryLevel?.let { "$it%" } ?: "—"}", fontSize = 11.sp, fontFamily = FontFamily.Monospace, color = NexoMuted)
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        if (!dev.isVerified) {
                            TextButton(
                                enabled = !busy,
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        val res = withContext(Dispatchers.IO) { NexoApiClient.startChallenge(context, dev.id) }
                                        if (res.ok) {
                                            activeChallengeDeviceId = dev.id
                                            activeChallengeCode = res.body?.optString("challenge_code")
                                            statusMsg = "Código generado en el servidor."
                                        } else {
                                            statusMsg = res.message
                                        }
                                        busy = false
                                    }
                                },
                            ) { Text("Verificar") }
                        }
                        TextButton(
                            enabled = !busy && dev.isVerified,
                            onClick = {
                                busy = true
                                scope.launch {
                                    val res = withContext(Dispatchers.IO) { NexoApiClient.searchDevice(context, dev.macHash) }
                                    statusMsg = if (res.ok) {
                                        val found = res.body?.optBoolean("encontrado") == true
                                        if (found) {
                                            val area = res.body?.optJSONObject("area_confianza")
                                            val cLat = area?.optDouble("lat_centroide") ?: 0.0
                                            val cLon = area?.optDouble("lon_centroide") ?: 0.0
                                            val rad = area?.optDouble("radio_metros") ?: 0.0
                                            val arr = res.body?.optJSONArray("ruta_historica")
                                            val pts = mutableListOf<Pair<Double, Double>>()
                                            if (arr != null) {
                                                for (i in 0 until arr.length()) {
                                                    val obj = arr.optJSONObject(i) ?: continue
                                                    pts.add(obj.optDouble("lat") to obj.optDouble("lon"))
                                                }
                                            }
                                            if (pts.isEmpty() && cLat != 0.0) {
                                                pts.add(cLat to cLon)
                                            }
                                            searchMapData = SearchMapData(
                                                alias = dev.alias,
                                                centerLat = cLat,
                                                centerLon = cLon,
                                                radiusMeters = rad,
                                                points = pts,
                                            )
                                            "✓ Hallado: ${pts.size} pts FIFO · Área ±${"%.1f".format(rad)} m."
                                        } else {
                                            searchMapData = null
                                            "Sin hallazgos recientes · reembolso 90 pts · Alerta 10 días activa."
                                        }
                                    } else {
                                        searchMapData = null
                                        res.message
                                    }
                                    busy = false
                                }
                            },
                        ) { Text("Extraviado", color = if (dev.isVerified) NexoCoral else NexoMuted) }
                        TextButton(
                            enabled = !busy,
                            onClick = {
                                busy = true
                                scope.launch {
                                    withContext(Dispatchers.IO) { NexoApiClient.deleteDevice(context, dev.id) }
                                    refreshCloudDevices()
                                }
                            },
                        ) { Text("Eliminar", color = NexoMuted) }
                    }
                }
            }
        }
    }
}

@Composable
private fun CloudSyncTab(savedRows: Int, onUploadedAndCleared: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val prefs = remember { context.getSharedPreferences(NexoApiClient.PREFS_NAME, Context.MODE_PRIVATE) }

    val baseUrl = NexoApiClient.DEFAULT_BASE_URL
    var email by remember { mutableStateOf(prefs.getString("email", "") ?: "") }
    var nickname by remember { mutableStateOf(prefs.getString("nickname", "") ?: "") }
    var password by remember { mutableStateOf("") }
    var token by remember { mutableStateOf(prefs.getString("token", "") ?: "") }
    var autoMinutes by remember { mutableIntStateOf(prefs.getInt("auto_upload_minutes", 30)) }
    var authStatusMsg by remember {
        mutableStateOf(
            if (token.isNotBlank()) "✓ Sesión activa en Nexo."
            else "Inicia sesión o crea tu cuenta de voluntario."
        )
    }
    var authIsError by remember { mutableStateOf(false) }
    var uploadStatusMsg by remember {
        mutableStateOf(
            if (autoMinutes > 0) "Auto-subida cada $autoMinutes min." else "Subida solo manual."
        )
    }
    var busy by remember { mutableStateOf(false) }
    var authBusy by remember { mutableStateOf(false) }

    fun savePrefs(newToken: String, newRefresh: String) {
        token = newToken
        prefs.edit()
            .putString("base_url", baseUrl)
            .putString("email", email.trim())
            .putString("nickname", nickname.trim())
            .putString("token", newToken)
            .putString("refresh_token", newRefresh)
            .apply()
    }

    Column(
        verticalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState()),
    ) {
        Surface(color = NexoNavyCard, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Cuenta Nexo", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = NexoText)
                Text("Conexión segura cifrada con renovación automática de sesión.", fontSize = 12.sp, color = NexoMuted)
                OutlinedTextField(value = email, onValueChange = { email = it }, label = { Text("Correo") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(value = nickname, onValueChange = { nickname = it }, label = { Text("Nickname (registro)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it },
                    label = { Text("Contraseña") },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    Button(
                        enabled = !busy,
                        modifier = Modifier.weight(1f),
                        onClick = {
                            if (email.isBlank() || password.isBlank()) {
                                authIsError = true
                                authStatusMsg = "Ingresa tu correo y contraseña."
                                return@Button
                            }
                            busy = true
                            authBusy = true
                            authIsError = false
                            authStatusMsg = "Conectando con Nexo…"
                            scope.launch {
                                val res = withContext(Dispatchers.IO) { NexoApiClient.login(baseUrl, email, password) }
                                if (res.ok) {
                                    val tk = res.body?.optString("access_token") ?: ""
                                    val rk = res.body?.optString("refresh_token") ?: ""
                                    withContext(Dispatchers.IO) { NexoApiClient.setAntennaActive(baseUrl, tk, true) }
                                    savePrefs(tk, rk)
                                    authIsError = false
                                    authStatusMsg = "✓ Sesión iniciada y antena activada."
                                } else {
                                    authIsError = true
                                    authStatusMsg = "No se pudo iniciar sesión: ${res.message}"
                                }
                                authBusy = false
                                busy = false
                            }
                        },
                    ) { Text("Entrar") }
                    OutlinedButton(
                        enabled = !busy,
                        modifier = Modifier.weight(1f),
                        onClick = {
                            if (email.isBlank() || nickname.isBlank() || password.isBlank()) {
                                authIsError = true
                                authStatusMsg = "Completa correo, nickname y contraseña para crear tu cuenta."
                                return@OutlinedButton
                            }
                            busy = true
                            authBusy = true
                            authIsError = false
                            authStatusMsg = "Creando cuenta en Nexo…"
                            scope.launch {
                                val res = withContext(Dispatchers.IO) { NexoApiClient.register(baseUrl, email, nickname, password) }
                                if (res.ok) {
                                    val tk = res.body?.optString("access_token") ?: ""
                                    val rk = res.body?.optString("refresh_token") ?: ""
                                    withContext(Dispatchers.IO) { NexoApiClient.setAntennaActive(baseUrl, tk, true) }
                                    savePrefs(tk, rk)
                                    authIsError = false
                                    authStatusMsg = "✓ Cuenta creada (+500 pts bono antena)."
                                } else {
                                    authIsError = true
                                    authStatusMsg = "No se pudo crear la cuenta: ${res.message}"
                                }
                                authBusy = false
                                busy = false
                            }
                        },
                    ) { Text("Crear cuenta") }
                }
                val isSuccess = authStatusMsg.startsWith("✓")
                val bannerColor = when {
                    authIsError -> NexoCoral.copy(alpha = 0.16f)
                    isSuccess -> NexoTeal.copy(alpha = 0.16f)
                    else -> NexoNavySoft
                }
                val textColor = when {
                    authIsError -> NexoCoral
                    isSuccess -> NexoTeal
                    else -> NexoMuted
                }
                Surface(color = bannerColor, shape = RoundedCornerShape(10.dp), modifier = Modifier.fillMaxWidth()) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp),
                    ) {
                        if (authBusy) {
                            CircularProgressIndicator(
                                color = NexoTeal,
                                strokeWidth = 2.dp,
                                modifier = Modifier.size(16.dp),
                            )
                        }
                        Text(authStatusMsg, fontSize = 12.sp, color = textColor)
                    }
                }
            }
        }

        Surface(color = NexoNavyCard, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Auto-subida en segundo plano", fontWeight = FontWeight.SemiBold, color = NexoText)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                    listOf(15 to "15m", 30 to "30m", 60 to "60m", 0 to "Manual").forEach { (mins, label) ->
                        val selected = autoMinutes == mins
                        if (selected) {
                            Button(
                                onClick = {},
                                colors = ButtonDefaults.buttonColors(containerColor = NexoTeal),
                                contentPadding = PaddingValues(horizontal = 4.dp, vertical = 6.dp),
                                modifier = Modifier.weight(1f),
                            ) { Text(label, color = NexoNavy, fontSize = 11.sp) }
                        } else {
                            OutlinedButton(
                                onClick = {
                                    autoMinutes = mins
                                    prefs.edit().putInt("auto_upload_minutes", mins).apply()
                                    uploadStatusMsg = if (mins > 0) "Auto-subida cada $mins min." else "Subida solo manual."
                                },
                                contentPadding = PaddingValues(horizontal = 4.dp, vertical = 6.dp),
                                modifier = Modifier.weight(1f),
                            ) { Text(label, fontSize = 11.sp) }
                        }
                    }
                }
                Text("Pendientes en disco: $savedRows resúmenes", fontWeight = FontWeight.SemiBold, color = NexoText)
                Button(
                    enabled = !busy && token.isNotBlank() && savedRows > 0,
                    colors = ButtonDefaults.buttonColors(containerColor = NexoTeal),
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        busy = true
                        uploadStatusMsg = "Subiendo lotes a Nexo…"
                        scope.launch {
                            val resultText = withContext(Dispatchers.IO) {
                                val rows = FieldStore(context).readPendingForUpload()
                                if (rows.isEmpty()) return@withContext "No hay lecturas locales para subir."
                                val res = NexoApiClient.uploadAllWithAutoRefresh(context, rows)
                                if (!res.ok) return@withContext "Error en subida (${res.code}): ${res.message}"
                                val okC = res.body?.optInt("aceptados") ?: 0
                                val dC = res.body?.optInt("descartados") ?: 0
                                val pC = res.body?.optInt("puntos_ganados") ?: 0
                                "OK:$okC:$dC:$pC"
                            }
                            if (resultText.startsWith("OK:")) {
                                val p = resultText.split(":")
                                onUploadedAndCleared()
                                uploadStatusMsg = "✓ Subidos ${p[1]} (${p[2]} desc. GPS) · +${p[3]} pts. Buffer limpiado."
                            } else {
                                uploadStatusMsg = resultText
                            }
                            busy = false
                        }
                    },
                ) {
                    Text("Subir ahora y limpiar buffer", fontWeight = FontWeight.Bold, color = NexoNavy)
                }
                Text(uploadStatusMsg, fontSize = 12.sp, color = if (uploadStatusMsg.startsWith("✓")) NexoTeal else NexoMuted)
            }
        }
    }
}

@Composable
private fun StatChip(label: String, value: String, valueColor: Color, modifier: Modifier) {
    Surface(color = NexoNavyCard, shape = RoundedCornerShape(10.dp), modifier = modifier) {
        Column(modifier = Modifier.padding(10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(value, fontWeight = FontWeight.Bold, fontSize = 18.sp, color = valueColor)
            Text(label, fontSize = 11.sp, color = NexoMuted)
        }
    }
}
