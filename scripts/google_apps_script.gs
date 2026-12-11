/**
 * Guarda los prospectos del bot en una hoja de Google Sheets.
 *
 * 1. Crea una hoja nueva en Google Sheets (con la cuenta de Caribe Digital).
 * 2. Extensiones > Apps Script, borra lo que haya y pega este archivo.
 * 3. Implementar > Nueva implementación > Tipo: Aplicación web
 *      Ejecutar como: Yo     ·     Quién tiene acceso: Cualquier usuario
 * 4. Copia la URL que termina en /exec y ponla en BOT_LEADS_WEBHOOK_URL.
 *
 * Nota: la URL es "secreta por oscuridad": cualquiera que la tenga podría agregar filas.
 * No la publiques.
 */
function doPost(e) {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(['Fecha', 'Negocio', 'Tipo', 'Le interesa', 'Nombre en WhatsApp', 'Número', 'Abrir chat', 'Estado']);
  }
  const d = JSON.parse(e.postData.contents);
  sheet.appendRow([
    d.created_at || new Date(),
    d.business || '',
    d.business_type || '',
    d.need || '',
    d.profile_name || '',
    "'" + (d.wa_id || ''),
    'https://wa.me/' + (d.wa_id || ''),
    'Nuevo',
  ]);
  return ContentService.createTextOutput(JSON.stringify({ ok: true })).setMimeType(ContentService.MimeType.JSON);
}
