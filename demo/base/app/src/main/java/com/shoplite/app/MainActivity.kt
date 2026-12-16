package com.shoplite.app

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import com.shoplite.app.payment.CheckoutActivity

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        startActivity(Intent(this, CheckoutActivity::class.java))
    }
}
