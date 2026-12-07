package ai.northstar.mediaos

import android.content.Context
import android.util.Xml
import org.json.JSONArray
import org.json.JSONObject
import org.xmlpull.v1.XmlPullParser
import java.net.HttpURLConnection
import java.net.URL

data class TrendItem(
    val title: String,
    val traffic: String,
    val publishedAt: String,
    val link: String,
)

data class TrendSnapshot(
    val region: String,
    val fetchedAt: Long,
    val source: String,
    val items: List<TrendItem>,
)

class TrendRepository(context: Context) {
    private val preferences = context.getSharedPreferences("northstar-trends", Context.MODE_PRIVATE)

    fun refresh(region: String): TrendSnapshot {
        val code = region.trim().uppercase()
        require(code.matches(Regex("^[A-Z]{2}$"))) { "Use a two-letter country code, for example US or PK" }
        val url = URL("https://trends.google.com/trending/rss?geo=$code")
        val connection = (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 15000
            readTimeout = 20000
            requestMethod = "GET"
            setRequestProperty("User-Agent", "Northstar-MediaOS/0.1 (trend research)")
        }
        try {
            require(connection.responseCode in 200..299) { "Trend source returned HTTP ${connection.responseCode}" }
            val parser = Xml.newPullParser()
            parser.setInput(connection.inputStream, "UTF-8")
            val items = mutableListOf<TrendItem>()
            var event = parser.eventType
            var insideItem = false
            var title = ""
            var traffic = ""
            var published = ""
            var link = ""
            var field = ""
            while (event != XmlPullParser.END_DOCUMENT && items.size < 30) {
                when (event) {
                    XmlPullParser.START_TAG -> {
                        if (parser.name == "item") {
                            insideItem = true
                            title = ""; traffic = ""; published = ""; link = ""
                        } else if (insideItem) field = parser.name.substringAfter(":")
                    }
                    XmlPullParser.TEXT -> if (insideItem) {
                        when (field) {
                            "title" -> title = parser.text.trim()
                            "approx_traffic" -> traffic = parser.text.trim()
                            "pubDate" -> published = parser.text.trim()
                            "link" -> link = parser.text.trim()
                        }
                    }
                    XmlPullParser.END_TAG -> if (parser.name == "item") {
                        if (title.isNotBlank()) items += TrendItem(title, traffic, published, link)
                        insideItem = false
                    } else if (insideItem && parser.name == field) field = ""
                }
                event = parser.next()
            }
            val snapshot = TrendSnapshot(code, System.currentTimeMillis(), "Google Trends RSS", items)
            preferences.edit().putString("latest", JSONObject().apply {
                put("region", snapshot.region)
                put("fetchedAt", snapshot.fetchedAt)
                put("source", snapshot.source)
                put("items", JSONArray().apply {
                    snapshot.items.forEach { item ->
                        put(JSONObject().apply {
                            put("title", item.title); put("traffic", item.traffic)
                            put("publishedAt", item.publishedAt); put("link", item.link)
                        })
                    }
                })
            }.toString()).apply()
            return snapshot
        } finally {
            connection.disconnect()
        }
    }

    fun cached(): TrendSnapshot? = runCatching {
        val root = JSONObject(preferences.getString("latest", null) ?: return null)
        val array = root.getJSONArray("items")
        TrendSnapshot(
            root.getString("region"), root.getLong("fetchedAt"), root.getString("source"),
            (0 until array.length()).map { index ->
                val item = array.getJSONObject(index)
                TrendItem(item.getString("title"), item.optString("traffic"),
                    item.optString("publishedAt"), item.optString("link"))
            }
        )
    }.getOrNull()
}
