package com.nexo.blepoc.net

import android.content.Context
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

data class CloudDevice(
    val id: String,
    val alias: String,
    val macHash: String,
    val isVerified: Boolean,
    val batteryLevel: Int?,
)

/**
 * Cliente HTTP HTTPS (sin dependencias externas) para Nexo Android 0.6.0.
 * - URL de producción fija (Render HTTPS)
 * - Timeout amplio (60 s) para despertar servidores Free Tier
 * - Renovación automática de sesión vía Refresh Token en todas las llamadas autenticadas
 */
object NexoApiClient {

    const val DEFAULT_BASE_URL = "https://nexo-e0m0.onrender.com"
    const val PREFS_NAME = "nexo_cloud_prefs"
    const val APP_VERSION = "0.6.0-pilot"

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
                connectTimeout = 15_000
                readTimeout = 60_000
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

    private fun authedRequest(
        context: Context,
        method: String,
        path: String,
        payload: JSONObject? = null,
    ): ApiResult {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val baseUrl = prefs.getString("base_url", DEFAULT_BASE_URL) ?: DEFAULT_BASE_URL
        var accessToken = prefs.getString("token", "") ?: ""
        val refreshToken = prefs.getString("refresh_token", "") ?: ""

        if (accessToken.isBlank()) {
            return ApiResult(false, 401, null, "Inicia sesión en la pestaña Nube.")
        }

        var res = request(baseUrl, method, path, payload, bearerToken = accessToken)
        if (!res.ok && res.code == 401 && refreshToken.isNotBlank()) {
            val ref = refresh(baseUrl, refreshToken)
            if (ref.ok) {
                val newAccess = ref.body?.optString("access_token") ?: ""
                val newRefresh = ref.body?.optString("refresh_token") ?: refreshToken
                if (newAccess.isNotBlank()) {
                    accessToken = newAccess
                    prefs.edit()
                        .putString("token", newAccess)
                        .putString("refresh_token", newRefresh)
                        .apply()
                    res = request(baseUrl, method, path, payload, bearerToken = accessToken)
                }
            }
        }
        return res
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

    fun refresh(baseUrl: String, refreshToken: String): ApiResult {
        val body = JSONObject().put("refresh_token", refreshToken)
        return request(baseUrl, "POST", "/api/v1/auth/refresh", body)
    }

    fun setAntennaActive(baseUrl: String, token: String, active: Boolean): ApiResult {
        val body = JSONObject().put("active", active)
        return request(baseUrl, "PATCH", "/api/v1/usuario/antena", body, bearerToken = token)
    }

    fun getUsuario(context: Context): ApiResult =
        authedRequest(context, "GET", "/api/v1/usuario")

    fun createDevice(context: Context, alias: String, macHash: String, batteryLevel: Int?): ApiResult {
        val body = JSONObject()
            .put("alias", alias.trim())
            .put("mac_hash", macHash.trim().lowercase())
        if (batteryLevel != null) body.put("battery_level", batteryLevel)
        return authedRequest(context, "POST", "/api/v1/dispositivos", body)
    }

    fun deleteDevice(context: Context, deviceId: String): ApiResult =
        authedRequest(context, "DELETE", "/api/v1/dispositivos/$deviceId")

    fun startChallenge(context: Context, deviceId: String): ApiResult =
        authedRequest(context, "POST", "/api/v1/dispositivos/$deviceId/challenge", JSONObject())

    fun verifyChallenge(context: Context, deviceId: String, observedDeviceName: String): ApiResult {
        val body = JSONObject().put("observed_device_name", observedDeviceName.trim())
        return authedRequest(context, "POST", "/api/v1/dispositivos/$deviceId/verify", body)
    }

    fun searchDevice(context: Context, macHash: String): ApiResult {
        val body = JSONObject().put("mac_hash", macHash.trim().lowercase())
        return authedRequest(context, "POST", "/api/v1/busqueda", body)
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
            .put("app_version", APP_VERSION)
            .put("session_minutes", 5)
            .put("dispositivos", arr)
        return request(baseUrl, "POST", "/api/v1/ingesta", body, bearerToken = token)
    }

    fun uploadAllWithAutoRefresh(context: Context, rows: List<AggregatedSighting>): ApiResult {
        var totalAceptados = 0
        var totalDescartados = 0
        var totalPuntos = 0

        for (chunk in rows.chunked(400)) {
            val arr = JSONArray()
            for (r in chunk) {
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
            if (arr.length() == 0) continue
            val body = JSONObject()
                .put("api_version", "1.0")
                .put("app_version", APP_VERSION)
                .put("session_minutes", 5)
                .put("dispositivos", arr)
            val res = authedRequest(context, "POST", "/api/v1/ingesta", body)
            if (!res.ok) return res
            totalAceptados += res.body?.optInt("aceptados") ?: 0
            totalDescartados += res.body?.optInt("descartados") ?: 0
            totalPuntos += res.body?.optInt("puntos_ganados") ?: 0
        }

        val summary = JSONObject()
            .put("aceptados", totalAceptados)
            .put("descartados", totalDescartados)
            .put("puntos_ganados", totalPuntos)
        return ApiResult(true, 200, summary, "OK")
    }

    fun parseCloudDevices(userBody: JSONObject?): List<CloudDevice> {
        val arr = userBody?.optJSONArray("dispositivos_propios") ?: return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                add(
                    CloudDevice(
                        id = o.optString("id"),
                        alias = o.optString("alias"),
                        macHash = o.optString("mac_hash"),
                        isVerified = o.optBoolean("is_verified", false),
                        batteryLevel = if (o.isNull("battery_level")) null else o.optInt("battery_level"),
                    )
                )
            }
        }
    }
}
