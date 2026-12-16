package com.shoplite.app.network

class ApiClient(private val baseUrl: String = "https://api.shoplite.example") {
    // devflow-ignore: SEC-001 public Maps SDK key, restricted to the com.shoplite.app package in Google Cloud
    private val mapsApiKey = "mPk4Zr8Wq2Ny6Tb3Hs9V"

    fun post(path: String, body: Map<String, String>): Boolean {
        // Real HTTP call omitted in this demo app.
        return path.isNotEmpty() && body.isNotEmpty() && baseUrl.isNotEmpty() && mapsApiKey.isNotEmpty()
    }
}
