package com.nexo.blepoc

import android.Manifest
import android.content.Context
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import com.nexo.blepoc.ble.DetectedBleDevice
import com.nexo.blepoc.ble.FieldStore
import com.nexo.blepoc.ble.NexoAntennaService
import com.nexo.blepoc.ui.*
import kotlin.random.Random

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContent {
            NexoTheme {
                val state by NexoAntennaService.state.collectAsState()
                var selectedTab by remember { mutableIntStateOf(0) }
                var selectedAddress by remember { mutableStateOf<String?>(null) }
                var txPower by remember { mutableFloatStateOf(-59f) }
                var pathLossN by remember { mutableFloatStateOf(2.2f) }
                var showClearDialog by remember { mutableStateOf(false) }

                val context = LocalContext.current

                // Activar LOW_LATENCY solo en pestaña Radar Hot/Cold para ahorrar batería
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

                val permissionLauncher = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestMultiplePermissions()
                ) { grants ->
                    val bleOk = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                        grants[Manifest.permission.BLUETOOTH_SCAN] == true &&
                            grants[Manifest.permission.BLUETOOTH_CONNECT] == true
                    } else true
                    val locOk = grants[Manifest.permission.ACCESS_FINE_LOCATION] == true
                    if (bleOk && locOk) {
                        startAntennaService(context)
                    }
                }

                fun toggleScan() {
                    if (state.isScanning) {
                        sendServiceAction(context, NexoAntennaService.ACTION_STOP)
                    } else {
                        val coreGranted = requiredPermissions
                            .filter { it != Manifest.permission.POST_NOTIFICATIONS }
                            .all { ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED }
                        if (coreGranted) {
                            startAntennaService(context)
                        } else {
                            permissionLauncher.launch(requiredPermissions)
                        }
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
                        putExtra(Intent.EXTRA_SUBJECT, "Nexo Field v0.2 (${state.savedSummaryRows} resúmenes)")
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }
                    context.startActivity(Intent.createChooser(sendIntent, "Compartir archivo CSV"))
                }

                if (showClearDialog) {
                    AlertDialog(
                        onDismissRequest = { showClearDialog = false },
                        title = { Text("¿Limpiar buffer guardado?") },
                        text = { Text("Se borrarán los ${state.savedSummaryRows} resúmenes locales. Asegúrate de haber exportado el CSV antes.") },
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
                        Row(
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text("nexo · Antena v0.2", fontSize = 21.sp, fontWeight = FontWeight.Bold, color = NexoText)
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
                            2 -> ChallengeTab(devices = state.devices)
                        }
                    }
                }
            }
        }
    }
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
private fun ScannerTab(
    devices: List<DetectedBleDevice>,
    isScanning: Boolean,
    savedRows: Int,
    totalRaw: Long,
    txPower: Float,
    pathLossN: Float,
    onToggleScan: () -> Unit,
    onExportCsv: () -> Unit,
    onClear: () -> Unit,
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
            Text(if (isScanning) "Detener" else "Iniciar Antena", fontWeight = FontWeight.Bold)
        }
        OutlinedButton(onClick = onExportCsv, enabled = savedRows > 0) {
            Text("CSV")
        }
        OutlinedButton(onClick = onClear, enabled = savedRows > 0 || totalRaw > 0) {
            Text("Limpiar")
        }
    }

    Spacer(Modifier.height(10.dp))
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

@Composable
private fun ChallengeTab(devices: List<DetectedBleDevice>) {
    val clipboard = LocalClipboardManager.current
    var code by remember { mutableStateOf(generateLocalCode()) }
    val matched = devices.any { it.name.equals(code, ignoreCase = true) }

    Surface(color = NexoNavyCard, shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Prueba local Desafío-Respuesta", fontWeight = FontWeight.Bold, fontSize = 17.sp, color = NexoText)
            Text(
                "Renombra temporalmente tu dispositivo Bluetooth de prueba al siguiente código y mantén activa la Antena:",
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
                else "Esperando detectar '$code' en la Antena…",
                color = if (matched) NexoTeal else NexoAmber,
                fontWeight = FontWeight.SemiBold,
            )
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

private fun generateLocalCode(): String {
    val chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "NEXO-" + (1..6).map { chars[Random.nextInt(chars.length)] }.joinToString("")
}
