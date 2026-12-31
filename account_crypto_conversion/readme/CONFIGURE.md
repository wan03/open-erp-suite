1. Give the people who set up conversions the group **Crypto treasury administrator**
   (_Administrador de tesorería en criptoactivos_), under _Crypto assets_. It includes
   the crypto treasury manager group of `account_crypto_ledger`. Name at least two of
   them if changes must be approved by a second person.
2. Open _Accounting ‣ Configuration ‣ Crypto assets ‣ Conversion settings_ (_Ajustes de
   conversión_). **Allow real conversions** (_Permitir conversiones reales_) is off by
   default; **Require approval by a second person** (_Exigir aprobación de una segunda
   persona_) makes every change of a protected setting wait for another administrator.
3. Open _Exchange accounts_ (_Cuentas de exchange_) and create one. Pick the connector
   (the simulator needs no key), paste the API key and secret (shown only as dots
   afterwards; protect the database and its backups, because they contain the key), link the exchange places and the money
   journals the proceeds land in, and fill in every limit on the _Limits_ tab.
4. Click **Check permissions** (_Verificar permisos_). The key must be able to trade
   and must not be able to withdraw. If the exchange cannot tell whether the key can
   withdraw, an administrator may confirm on the _Access check_ tab that it cannot.
5. Create a **Conversion rule** (_Reglas de conversión_) for each crypto asset to sell,
   and set that asset to _Convertir_ in the crypto asset settings of
   `account_crypto_ledger`.
6. Untick **Dry run** (_Simulación_) on the exchange account and tick **Active**. While
   dry run is on, conversions are only simulated and logged.

With the two-person rule on, steps 2 to 6 create change requests; another administrator
approves them under _Crypto assets ‣ Change requests_ (_Solicitudes de cambio_).
