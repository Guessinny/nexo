package com.nexo.blepoc

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.nexo.blepoc.ble.BleFieldScanner
import com.nexo.blepoc.ble.DetectedBleDevice
import com.nexo.blepoc.ui.*
import java.io.File
import kotlin.random.Random

class MainActivity : ComponentActivity() {
    private lateinit var scanner: BleFieldScanner

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContent {
            NexoTheme {
                var devices by remember { mutableStateOf<List<DetectedBleDevice>>(emptyList()) }
                var statusText by remember { mutableStateOf("Listo para prueba BLE en campo") }
                var isScanning by remember { mutableStateOf(false) }
                var selectedTab by remember { mutableIntStateOf(0) }
                var selectedAddress by remember { mutableStateOf<String?>(null) }
                var txPower by remember { mutableFloatStateOf(-59f) }
                var pathLossN by remember { mutableFloatStateOf(2.2f) }

                val context = LocalContext.current

                LaunchedEffect(Unit) {
                    scanner = BleFieldScanner(
                        context = context,
                        onDevicesUpdated = { devices = it },
                        onStatusChanged = {
                            statusText = it
                            isScanning = scanner.isScanning
                        },
                    )
                }

                DisposableEffect(Unit) {
                    onDispose {
                        if (::scanner.isInitialized) scanner.cleanup()
                    }
                }

                val requiredPermissions = remember {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                        arrayOf(
                            Manifest.permission.BLUETOOTH_SCAN,
                            Manifest.permission.BLUETOOTH_CONNECT,
                            Manifest.permission.ACCESS_FINE_LOCATION,
                        )
                    } else {
                        arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
                    }
                }

                val permissionLauncher = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestMultiplePermissions()
                ) { grants ->
                    if (grants.values.all { it }) {
                        scanner.startScan()
                        isScanning = true
                    } else {
                        statusText = "Permisos de Bluetooth/ubicación necesarios para la prueba."
                    }
                }

                fun toggleScan() {
                    if (isScanning) {
                        scanner.stopScan()
                        isScanning = false
                    } else {
                        val allGranted = requiredPermissions.all {
                            ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
                        }
                        if (allGranted) {
                            scanner.startScan()
                            isScanning = true
                        } else {
                            permissionLauncher.launch(requiredPermissions)
                        }
                    }
                }

                fun shareCsv() {
                    val file = File(context.cacheDir, "nexo_ble_field_log.csv")
                    file.writeText(scanner.exportCsv())
                    val sendIntent = Intent(Intent.ACTION_SEND).apply {
                        type = "text/plain"
                        putExtra(Intent.EXTRA_SUBJECT, "Nexo BLE PoC — Registro de Campo")
                        putExtra(Intent.EXTRA_TEXT, scanner.exportCsv().take(40_000))
                    }
                    context.startActivity(Intent.createChooser(sendIntent, "Compartir registro BLE (CSV)"))
                }

                Scaffold(
                    containerColor = NexoNavy,
                    bottomBar = {
                        NavigationBar(containerColor = NexoNavyCard) {
                            NavigationBarItem(
                                selected = selectedTab == 0,
                                onClick = { selectedTab = 0 },
                                label = { Text("Escáner") },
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
                                label = { Text("Desafío") },
                                icon = { Text("🔒") },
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
                        Text("nexo · BLE PoC", fontSize = 22.sp, fontWeight = FontWeight.Bold, color = NexoText)
                        Text(statusText, fontSize = 13.sp, color = NexoMuted)
                        Spacer(Modifier.height(12.dp))

                        when (selectedTab) {
                            0 -> ScannerTab(
                                devices = devices,
                                isScanning = isScanning,
                                txPower = txPower,
                                pathLossN = pathLossN,
                                onToggleScan = ::toggleScan,
                                onExportCsv = ::shareCsv,
                                onReadBattery = { scanner.readBatteryLevel(it) },
                                onOpenRadar = {
                                    selectedAddress = it.address
                                    selectedTab = 1
                                },
                            )
                            1 -> HotColdTab(
                                target = devices.find { it.address == selectedAddress } ?: devices.firstOrNull(),
                                txPower = txPower,
                                pathLossN = pathLossN,
                                onTxPowerChange = { txPower = it },
                                onPathLossChange = { pathLossN = it },
                            )
                            2 -> ChallengeTab(devices = devices)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ScannerTab(
    devices: List<DetectedBleDevice>,
    isScanning: Boolean,
    txPower: Float,
    pathLossN: Float,
    onToggleScan: () -> Unit,
    onExportCsv: () -> Unit,
    onReadBattery: (DetectedBleDevice) -> Unit,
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
            Text(if (isScanning) "Detener escaneo" else "Iniciar escaneo BLE", fontWeight = FontWeight.Bold)
        }
        OutlinedButton(onClick = onExportCsv, enabled = devices.isNotEmpty()) {
            Text("CSV")
        }
    }

    Spacer(Modifier.height(10.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
        StatChip("Total", "${devices.size}", NexoText, Modifier.weight(1f))
        StatChip("MAC estable", "$stableCount", NexoTeal, Modifier.weight(1f))
        StatChip("MAC rotativa", "$randomCount", NexoAmber, Modifier.weight(1f))
    }

    Spacer(Modifier.height(12.dp))
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(devices, key = { it.address }) { dev ->
            val dist = BleFieldScanner.rssiToDistanceMeters(dev.rssi, txPower, pathLossN)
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
                        "hash: ${dev.macHash} · ${dev.rssi} dBm · ~${"%.1f".format(dist)} m · ${dev.seenCount}x",
                        fontSize = 12.sp,
                        fontFamily = FontFamily.Monospace,
                        color = NexoMuted,
                    )
                    Spacer(Modifier.height(6.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "Batería: ${dev.batteryLevel?.let { "$it%" } ?: "—"}",
                            fontSize = 12.sp,
                            color = NexoText,
                            modifier = Modifier.weight(1f),
                        )
                        TextButton(onClick = { onReadBattery(dev) }) { Text("Leer GATT") }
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
        Text("Primero escanea y selecciona un dispositivo en la pestaña Escáner.", color = NexoMuted)
        return
    }
    val dist = BleFieldScanner.rssiToDistanceMeters(target.rssi, txPower, pathLossN)
    val label = when {
        target.rssi >= -62 -> "CALIENTE (Muy cerca)"
        target.rssi >= -76 -> "TIBIO (Acercándote)"
        else -> "FRÍO (Lejos)"
    }
    val color = when {
        target.rssi >= -62 -> NexoTeal
        target.rssi >= -76 -> NexoAmber
        else -> NexoCold
    }

    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
        Text(target.name, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = NexoText)
        Text("hash: ${target.macHash}", fontSize = 12.sp, color = NexoMuted, fontFamily = FontFamily.Monospace)
        Spacer(Modifier.height(24.dp))

        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .size(200.dp)
                .clip(CircleShape)
                .background(color.copy(alpha = 0.18f)),
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text("${target.rssi} dBm", fontSize = 28.sp, fontWeight = FontWeight.Bold, color = color)
                Text("Aprox. ${"%.1f".format(dist)} m", fontSize = 16.sp, color = NexoText)
                Text(label, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = color)
            }
        }

        Spacer(Modifier.height(20.dp))
        Text("Muévete lentamente, el indicador te guiará al dispositivo.", color = NexoMuted, fontSize = 13.sp)
        Spacer(Modifier.height(20.dp))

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

@Composable
private fun ChallengeTab(devices: List<DetectedBleDevice>) {
    val clipboard = LocalClipboardManager.current
    var code by remember { mutableStateOf(generateLocalCode()) }
    val matched = devices.any { it.name.equals(code, ignoreCase = true) }

    Surface(color = NexoNavyCard, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Prueba local Desafío-Respuesta", fontWeight = FontWeight.Bold, fontSize = 17.sp, color = NexoText)
            Text(
                "Renombra temporalmente tu dispositivo Bluetooth de prueba al siguiente código y mantén activo el escaneo:",
                fontSize = 13.sp,
                color = NexoMuted,
            )
            Text(code, fontSize = 26.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace, color = NexoTeal)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { clipboard.setText(AnnotatedString(code)) }) { Text("Copiar código") }
                OutlinedButton(onClick = { code = generateLocalCode() }) { Text("Nuevo código") }
            }
            Text(
                if (matched) "✓ ¡Dispositivo verificado! Nombre detectado en vivo."
                else "Esperando detectar '$code' en el escáner…",
                color = if (matched) NexoTeal else NexoAmber,
                fontWeight = FontWeight.SemiBold,
            )
        }
    }
}

@Composable
private fun StatChip(label: String, value: String, valueColor: androidx.compose.ui.graphics.Color, modifier: Modifier) {
    Surface(color = NexoNavyCard, shape = RoundedCornerShape(10.dp), modifier = modifier) {
        Column(modifier = Modifier.padding(10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(value, fontWeight = FontWeight.Bold, fontSize = 18.sp, color = valueColor)
            Text(label, fontSize = 11.sp, color = NexoMuted)
        }
    }
}

private fun generateLocalCode(): String {
    val chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "NEXO-" + (1..6).map { chars[Random.nextInt(chars.length)] }.joinToString("")
}
