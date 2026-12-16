package com.shoplite.app.network

class ApiClient(private val baseUrl: String = "https://api.shoplite.example") {
    fun post(path: String, body: Map<String, String>): Boolean {
        // Real HTTP call omitted in this demo app.
        return path.isNotEmpty() && body.isNotEmpty() && baseUrl.startsWith("https://")
    }
}
