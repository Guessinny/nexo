package com.nexo.blepoc.net

import com.nexo.blepoc.ble.AggregatedSighting
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL

data class ApiResult(
    val ok: Boolean,
    val code: Int,
    val body: JSONObject?,
    val message: String,
)

/**
 * Cliente HTTP ligero (sin dependencias externas) para conectar Nexo Android 0.3
 * directamente con el backend FastAPI (local en Docker o nube Free Tier).
 */
object NexoApiClient {

    private fun request(
        baseUrl: String,
        method: String,
        path: String,
        payload: JSONObject? = null,
        bearerToken: String? = null,
    ): ApiResult {
        return try {
            val cleanBase = baseUrl.trim().trimEnd('/')
            val conn = (URL("$cleanBase$path").openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = 10_000
                readTimeout = 20_000
                setRequestProperty("Content-Type", "application/json; charset=UTF-8")
                if (!bearerToken.isNullOrBlank()) {
                    setRequestProperty("Authorization", "Bearer $bearerToken")
                }
                if (payload != null) {
                    doOutput = true
                    outputStream.use { os -> os.write(payload.toString().toByteArray(Charsets.UTF_8)) }
                }
            }

            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.let { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).use { r -> r.readText() } } ?: "{}"
            val json = try { JSONObject(text) } catch (_: Exception) { null }
            val msg = json?.optString("mensaje")?.ifBlank { null }
                ?: json?.optString("detail")?.ifBlank { null }
                ?: "HTTP $code"
            ApiResult(ok = code in 200..299, code = code, body = json, message = msg)
        } catch (e: Exception) {
            ApiResult(ok = false, code = 0, body = null, message = e.message ?: "Error de red")
        }
    }

    fun register(baseUrl: String, email: String, nickname: String, password: String): ApiResult {
        val body = JSONObject()
            .put("email", email.trim())
            .put("nickname", nickname.trim())
            .put("password", password)
        return request(baseUrl, "POST", "/api/v1/auth/register", body)
    }

    fun login(baseUrl: String, email: String, password: String): ApiResult {
        val body = JSONObject()
            .put("email", email.trim())
            .put("password", password)
        return request(baseUrl, "POST", "/api/v1/auth/login", body)
    }

    fun setAntennaActive(baseUrl: String, token: String, active: Boolean): ApiResult {
        val body = JSONObject().put("active", active)
        return request(baseUrl, "PATCH", "/api/v1/usuario/antena", body, bearerToken = token)
    }

    fun uploadBatch(baseUrl: String, token: String, rows: List<AggregatedSighting>): ApiResult {
        val arr = JSONArray()
        for (r in rows) {
            val lat = r.lat ?: continue
            val lon = r.lon ?: continue
            val prec = r.precisionGps ?: continue
            if (prec <= 0f) continue
            arr.put(
                JSONObject()
                    .put("mac_hash", r.macHash)
                    .put("rssi", r.medianRssi)
                    .put("lat", lat)
                    .put("lon", lon)
                    .put("timestamp", r.timestampMs / 1000L)
                    .put("precision_gps", prec.toDouble())
            )
        }
        if (arr.length() == 0) {
            return ApiResult(false, 0, null, "No hay lecturas con GPS válido para subir.")
        }
        val body = JSONObject()
            .put("api_version", "1.0")
            .put("session_minutes", 5)
            .put("dispositivos", arr)
        return request(baseUrl, "POST", "/api/v1/ingesta", body, bearerToken = token)
    }
}
