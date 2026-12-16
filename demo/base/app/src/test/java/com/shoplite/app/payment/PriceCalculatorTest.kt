package com.shoplite.app.payment

import org.junit.Assert.assertEquals
import org.junit.Test

class PriceCalculatorTest {
    @Test fun appliesDiscountThenGst() {
        assertEquals(74_045, PriceCalculator.total(listOf(49_900, 19_900), discountPercent = 10))
    }
}
