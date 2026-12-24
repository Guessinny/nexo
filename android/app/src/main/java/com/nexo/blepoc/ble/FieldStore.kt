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
    private val lock = Any()

    init {
        ensureHeader()
    }

    private fun ensureHeader() {
        synchronized(lock) {
            if (!csvFile.exists() || csvFile.length() == 0L) {
                csvFile.writeText("$CSV_HEADER\n")
            }
        }
    }

    fun appendBatch(rows: List<AggregatedSighting>): Int {
        if (rows.isEmpty()) return 0
        synchronized(lock) {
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

    fun countSavedRows(): Int {
        synchronized(lock) {
            if (!csvFile.exists()) return 0
            val lines = csvFile.useLines { seq -> seq.count() }
            return (lines - 1).coerceAtLeast(0)
        }
    }

    fun getExportFile(): File {
        synchronized(lock) {
            ensureHeader()
            return csvFile
        }
    }

    fun clear() {
        synchronized(lock) {
            csvFile.writeText("$CSV_HEADER\n")
        }
    }

    companion object {
        const val CSV_HEADER = "timestamp_ms,mac_hash,is_random_mac,median_rssi,samples,lat,lon,precision_gps,battery"
    }
}
