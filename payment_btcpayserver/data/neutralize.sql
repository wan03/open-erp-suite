-- disable the BTCPay credentials of a neutralized database
UPDATE payment_provider
   SET btcpay_api_key = NULL,
       btcpay_webhook_secret = NULL;
