-- R8: a neutralized copy keeps no Binance credentials nor certificate store.
UPDATE payment_provider
   SET binance_api_key = NULL,
       binance_secret_key = NULL,
       binance_cert_new = NULL,
       binance_cert_old = NULL,
       binance_cert_refreshed_at = NULL;
