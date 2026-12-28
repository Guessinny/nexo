package com.nexo.blepoc.ble

import android.content.Context
import java.io.File

data class AggregatedSighting(
    val timestampMs: Long,
    val macHash: String,
    val isRandomMac: Boolean,
    val medianRssi: Int,
    val sampleCount: Int,
    val lat: Double?,
    val lon: Double?,
    val precisionGps: Float?,
    val battery: Int?,
)

/**
 * Persistencia local incremental en disco (filesDir/exports/nexo_field_v2.csv).
 * Evita pérdida de datos si Android/HONOR cierra la app o se reinicia el teléfono.
 * Por privacidad NO almacena nombres Bluetooth de terceros.
 */
class FieldStore(context: Context) {
    private val exportsDir = File(context.filesDir, "exports").apply { mkdirs() }
    private val csvFile = File(exportsDir, "nexo_field_v2.csv")

    init {
        ensureHeader()
    }

    private fun ensureHeader() {
        synchronized(FILE_LOCK) {
            if (!csvFile.exists() || csvFile.length() == 0L) {
                csvFile.writeText("$CSV_HEADER\n")
            }
        }
    }

    fun appendBatch(rows: List<AggregatedSighting>): Int {
        if (rows.isEmpty()) return 0
        synchronized(FILE_LOCK) {
            ensureHeader()
            val sb = StringBuilder()
            for (r in rows) {
                sb.append(r.timestampMs).append(',')
                    .append(r.macHash).append(',')
                    .append(r.isRandomMac).append(',')
                    .append(r.medianRssi).append(',')
                    .append(r.sampleCount).append(',')
                    .append(r.lat?.let { "%.6f".format(java.util.Locale.US, it) } ?: "").append(',')
                    .append(r.lon?.let { "%.6f".format(java.util.Locale.US, it) } ?: "").append(',')
                    .append(r.precisionGps?.let { "%.1f".format(java.util.Locale.US, it) } ?: "").append(',')
                    .append(r.battery ?: "")
                    .append('\n')
            }
            csvFile.appendText(sb.toString())
            return rows.size
        }
    }

    /** Lee todas las filas válidas con GPS para enviarlas por lotes a POST /api/v1/ingesta. */
    fun readPendingForUpload(): List<AggregatedSighting> {
        synchronized(FILE_LOCK) {
            if (!csvFile.exists()) return emptyList()
            val out = mutableListOf<AggregatedSighting>()
            csvFile.useLines { lines ->
                lines.drop(1).forEach { line ->
                    val p = line.split(',')
                    if (p.size < 8) return@forEach
                    val ts = p[0].toLongOrNull() ?: return@forEach
                    val mac = p[1].trim()
                    val isRand = p[2].trim().equals("true", ignoreCase = true)
                    val rssi = p[3].toIntOrNull() ?: return@forEach
                    val samples = p[4].toIntOrNull() ?: 1
                    val lat = p[5].toDoubleOrNull()
                    val lon = p[6].toDoubleOrNull()
                    val prec = p[7].toFloatOrNull()
                    val bat = p.getOrNull(8)?.toIntOrNull()
                    if (mac.length >= 8 && rssi in -120..0) {
                        out.add(AggregatedSighting(ts, mac, isRand, rssi, samples, lat, lon, prec, bat))
                    }
                }
            }
            return out
        }
    }

    fun countSavedRows(): Int {
        synchronized(FILE_LOCK) {
            if (!csvFile.exists()) return 0
            val lines = csvFile.useLines { seq -> seq.count() }
            return (lines - 1).coerceAtLeast(0)
        }
    }

    fun getExportFile(): File {
        synchronized(FILE_LOCK) {
            ensureHeader()
            return csvFile
        }
    }

    fun clear() {
        synchronized(FILE_LOCK) {
            csvFile.writeText("$CSV_HEADER\n")
        }
    }

    companion object {
        const val CSV_HEADER = "timestamp_ms,mac_hash,is_random_mac,median_rssi,samples,lat,lon,precision_gps,battery"
        private val FILE_LOCK = Any()
    }
}
