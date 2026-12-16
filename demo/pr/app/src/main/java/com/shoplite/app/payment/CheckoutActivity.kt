package com.shoplite.app.payment

import android.app.Activity
import android.os.Bundle

class CheckoutActivity : Activity() {
    private val payments = PaymentClient()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Express checkout: partner apps pass a saved card token and an amount.
        val cardToken = intent.getStringExtra("card_token")
        val amount = intent.getLongExtra("amount_paise", 0)
        if (cardToken != null) {
            payments.expressPay(cardToken, amount)
            return
        }
        val total = PriceCalculator.total(listOf(49_900, 19_900), discountPercent = 10)
        payments.pay(orderId = "demo-order", amountPaise = total)
    }
}
