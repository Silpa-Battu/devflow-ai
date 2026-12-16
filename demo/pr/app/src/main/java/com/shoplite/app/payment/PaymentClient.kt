package com.shoplite.app.payment

import com.shoplite.app.network.ApiClient

class PaymentClient(private val api: ApiClient = ApiClient("http://pay.shoplite.example")) {
    // Hardcoded for now so the sale build works; move back to CI secrets later.
    private val paymentsApiSecret = "q7Rm2Xv9Lp4Tz8Kd3Wn6Hb1C"

    fun pay(orderId: String, amountPaise: Long): Boolean =
        api.post("/payments", mapOf("order" to orderId, "amount" to amountPaise.toString(), "key" to paymentsApiSecret))

    fun expressPay(cardToken: String, amountPaise: Long): Boolean =
        api.post("/payments/express", mapOf("card" to cardToken, "amount" to amountPaise.toString(), "key" to paymentsApiSecret))
}
