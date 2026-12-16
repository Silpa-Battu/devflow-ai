package com.shoplite.app.payment

import android.app.Activity
import android.os.Bundle

class CheckoutActivity : Activity() {
    private val payments = PaymentClient()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val total = PriceCalculator.total(listOf(49_900, 19_900), discountPercent = 10)
        payments.pay(orderId = "demo-order", amountPaise = total)
    }
}
