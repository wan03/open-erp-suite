**Dónde presta servicio Kraken.** Según lo que Kraken publicaba el 2026-12-31, Kraken
atiende a clientes en los Estados Unidos excepto en Maine y Nueva York, y no ofrece XMR
(Monero) a clientes del Espacio Económico Europeo, el Reino Unido, Canadá, Australia ni
los Emiratos Árabes Unidos. Esto cambia con el tiempo: la empresa debe comprobar por su
cuenta que puede usar Kraken y cada criptoactivo antes de activar las conversiones.

**Crear la clave de API en Kraken**, paso a paso:

1. En Kraken, abra la configuración de la cuenta y cree una clave de API nueva solo para
   este sistema.
2. Marque únicamente estos permisos:
   - "Funds permissions – Query" (consultar fondos);
   - "Orders and trades – Query open orders & trades" (consultar órdenes abiertas);
   - "Orders and trades – Query closed orders & trades" (consultar órdenes cerradas);
   - "Orders and trades – Create & modify orders" (crear órdenes, para vender);
   - "Data – Query ledger entries" (consultar el libro de movimientos, para conciliar).
3. No marque nunca ninguno de estos permisos:
   - "Withdraw" (retirar fondos);
   - "Deposit" (depositar);
   - "Earn" (productos de rendimiento);
   - "Add withdrawal addresses" (añadir direcciones de retiro);
   - "Update withdrawal addresses" (cambiar direcciones de retiro).

   Con "Withdraw", "Earn" o los permisos de direcciones de retiro, la cuenta no sale de
   simulación.
4. Limite la clave a la dirección IP del servidor (lista de IP permitidas).
5. No ponga contraseña de dos factores a la clave: el conector no la envía, y una clave
   que la exige no pasa la verificación de permisos (se muestra el texto de Kraken).
6. Copie la clave y el secreto. Kraken muestra el secreto una sola vez.

**Configurar la cuenta de exchange** (grupo _Administrador de tesorería en
criptoactivos_):

1. En _Cuentas de exchange_, cree una cuenta con el conector _Kraken_ y pegue la clave
   y el secreto. Después de guardar no se vuelven a mostrar.
2. Vincule una ubicación de tipo exchange por cada criptoactivo que vaya a vender (por
   ejemplo "Kraken – BTC") y un diario bancario por cada moneda en que venda (por
   ejemplo "Kraken – USD"). Complete todos los límites.
3. Pulse **Verificar permisos**. La clave debe poder crear órdenes y no debe poder
   retirar fondos.
4. Pulse **Actualizar mercados** y revise, en la pestaña _Mercados de Kraken_, que cada
   ubicación tiene su mercado _En línea_.
5. Siga los pasos de `account_crypto_conversion` para crear las reglas y salir de
   simulación.
