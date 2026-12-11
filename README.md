# Bot de WhatsApp: Caribe Digital Soluciones

Bot con menú (sin IA) para WhatsApp, construido con **Python + FastAPI** sobre la **API oficial de WhatsApp (Meta Cloud API)**.

Sirve para dos cosas: atiende a los clientes de Caribe Digital, y es la **demo en vivo** de lo que se le vende a cada negocio.

**Qué hace:**
- Saluda por nombre y muestra un menú interactivo con lista de opciones. También entiende números ("1") y palabras clave ("cuánto cuesta").
- **Servicios y precios** y **ejemplos de trabajos**, con botones de respuesta.
- **Muestra gratis:** pregunta el nombre del negocio, el tipo y el servicio que le interesa, guarda el prospecto en SQLite y, si lo configuras, en Google Sheets. También le avisa al dueño por WhatsApp.
- **Hablar con una persona:** el bot se pausa 12 horas (configurable) para que respondas tú, y vuelve si el cliente escribe *menú*.
- Verifica la firma de Meta (`X-Hub-Signature-256`), ignora reintentos duplicados y responde rápido para que Meta no reenvíe.
- Todos los textos están en `content/caribe_digital.json`. **Para hacerle un bot a un cliente, copia ese archivo y cambia los textos**, sin tocar el código.

## Probarlo ya (sin cuenta de Meta)

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt pytest
.venv\Scripts\python -m app.simulate --name "Ana"
.venv\Scripts\python -m pytest -q
```

## Ponerlo en tu WhatsApp (paso a paso)

### 1. Cuenta de Meta (la haces tú)
1. Entra a https://developers.facebook.com con la cuenta de Facebook que vas a usar para el negocio y regístrate como desarrollador.
2. **Crear app**, tipo **Empresa** (Business), y agrega el producto **WhatsApp**. Meta te pedirá crear o elegir un portafolio comercial (Meta Business): ponle *Caribe Digital Soluciones*.
3. En **WhatsApp > Configuración de la API** verás:
   - Un **número de prueba** gratis y su **Phone number ID**. Copia este ID en `WA_PHONE_NUMBER_ID`.
   - Un **token de acceso temporal**, que dura unas 24 horas. Cópialo en `WA_ACCESS_TOKEN` para las pruebas.
   - Una sección **"Para"**: agrega tu número personal y verifícalo con el código que te llega. Con el número de prueba, el bot solo puede escribirle a números agregados ahí (hasta 5).
4. En **Configuración de la app > Básica** copia la **Clave secreta de la app** en `WA_APP_SECRET`.
5. Inventa una palabra secreta para `WA_VERIFY_TOKEN`, por ejemplo una frase larga sin espacios.

### 2. Publicar el servidor
El webhook necesita una URL pública con HTTPS.
- **Render (gratis):** sube este repositorio a GitHub, entra a https://render.com, elige *New > Blueprint* y selecciona el repositorio, que ya trae `render.yaml`. Llena las variables de entorno en Render.
  - ⚠️ El plan gratis "se duerme" tras unos minutos sin uso: el primer mensaje puede tardar 30 a 60 segundos. Meta reintenta y el bot no responde dos veces.
  - ⚠️ El disco del plan gratis se borra al redesplegar. Por eso conviene activar Google Sheets (paso 4) para no perder prospectos.
- **Alternativas:** los créditos de GitHub Education (DigitalOcean o Azure) con el `Dockerfile`, o un servidor pequeño de pago, unos USD 5 al mes, para que no se duerma.

### 3. Conectar el webhook
En Meta: **WhatsApp > Configuración > Webhook > Editar**
- **URL de devolución:** `https://TU-APP.onrender.com/webhook`
- **Token de verificación:** el mismo `WA_VERIFY_TOKEN`
- Guarda, y en **Campos del webhook** suscribe **`messages`**.

Escríbele "hola" al número de prueba desde tu celular verificado. El bot debe responder.

### 4. (Opcional) Prospectos en Google Sheets
Sigue las instrucciones de `scripts/google_apps_script.gs` y pon la URL `/exec` en `BOT_LEADS_WEBHOOK_URL`.

### 5. Avisos al dueño
Pon tu WhatsApp personal en `BOT_OWNER_WA_ID`, solo dígitos con 57 adelante.

⚠️ WhatsApp solo deja que el negocio te escriba libremente durante las 24 horas siguientes a tu último mensaje al número del bot. Escríbele "hola" al bot una vez al día desde tu número personal: tus mensajes no activan el bot. Si la ventana está cerrada, el prospecto queda guardado igual en SQLite y en la hoja.

### 6. Número definitivo y token permanente
- **Número propio:** en *WhatsApp > Configuración de la API > Agregar número de teléfono* registra el número del negocio. Normalmente debe ser un número que **no** esté activo en la app de WhatsApp; lo más simple es una SIM nueva. Meta ha empezado a permitir usar el mismo número de la app WhatsApp Business con la API ("coexistencia"); revisa si te aparece esa opción.
- **Token permanente:** en Meta Business Suite ve a *Configuración del negocio > Usuarios del sistema*, crea un usuario del sistema administrador, asígnale la app y la cuenta de WhatsApp y genera un token con los permisos `whatsapp_business_messaging` y `whatsapp_business_management`. Reemplaza el token temporal.
- **Costos:** responder dentro de las 24 horas a quien escribe primero no se cobra. Los mensajes que inicia el negocio (plantillas de marketing, recordatorios) se cobran según las tarifas vigentes de Meta.

## Estructura
```
app/engine.py      máquina de estados de la conversación (no depende de Meta)
app/whatsapp.py    webhook de Meta: firma, lectura de mensajes, payloads de envío
app/main.py        servidor FastAPI (/webhook, /health)
app/store.py       SQLite: sesiones, prospectos, ids de mensajes procesados
app/notify.py      avisos al dueño y envío a Google Sheets
app/simulate.py    chat en la terminal para probar sin Meta
content/*.json     todos los textos del bot (uno por cliente)
```
