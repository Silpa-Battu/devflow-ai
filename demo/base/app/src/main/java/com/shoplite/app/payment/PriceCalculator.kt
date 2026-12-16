package com.shoplite.app.payment

object PriceCalculator {
    /** Total in paise, with GST applied once to the discounted subtotal. */
    fun total(itemsPaise: List<Long>, discountPercent: Int, gstPercent: Int = 18): Long {
        require(discountPercent in 0..100) { "discount must be 0..100" }
        val subtotal = itemsPaise.sum()
        val discounted = subtotal - subtotal * discountPercent / 100
        return discounted + discounted * gstPercent / 100
    }
}
