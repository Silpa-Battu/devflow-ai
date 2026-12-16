package com.shoplite.app.payment

import com.shoplite.app.network.ApiClient

class PaymentClient(private val api: ApiClient = ApiClient()) {
    // The payment key is injected at build time from CI secrets, never stored in the code.
    private val apiKey: String = System.getenv("SHOPLITE_PAYMENTS_KEY") ?: ""

    fun pay(orderId: String, amountPaise: Long): Boolean =
        api.post("/payments", mapOf("order" to orderId, "amount" to amountPaise.toString(), "key" to apiKey))
}
