package com.jamesstudiope.mifinanzas;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;

/** Muestra la app publicada en Render a pantalla completa, con las cuentas y datos de siempre. */
public class MainActivity extends Activity {
    private static final int GUARDAR = 1;
    private static final int ELEGIR = 2;
    private static final int FONDO = Color.rgb(2, 8, 35);
    private static final List<String> ENLACES_DE_FUERA =
            Arrays.asList("https", "http", "whatsapp", "mailto", "tel");

    private SharedPreferences ajustes;
    private FrameLayout raiz;
    private LinearLayout aviso;
    private WebView web;
    private String puente;
    private String enlace;
    private boolean fallo;
    private int reintentos;
    private long ultimoAtras;
    private ValueCallback<Uri[]> alElegir;

    @Override
    protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        ajustes = getSharedPreferences("ajustes", MODE_PRIVATE);
        puente = leerPuente();

        raiz = new FrameLayout(this);
        raiz.setBackgroundColor(FONDO);
        crearWeb();
        aviso = new LinearLayout(this);
        aviso.setOrientation(LinearLayout.VERTICAL);
        aviso.setGravity(Gravity.CENTER);
        aviso.setBackgroundColor(FONDO);
        aviso.setPadding(dp(28), dp(28), dp(28), dp(28));
        aviso.setClickable(true);
        raiz.addView(aviso, llenar());
        setContentView(raiz);
        respetarBarrasYTeclado();

        // El enlace que viene en el APK manda sobre el que se escribió a mano.
        enlace = BuildConfig.ENLACE.isEmpty() ? ajustes.getString("enlace", "") : BuildConfig.ENLACE;
        if (enlace.isEmpty()) {
            pedirEnlace("");
        } else {
            cargar();
        }
    }

    // -------- LA PÁGINA --------
    @SuppressLint("SetJavaScriptEnabled")
    private void crearWeb() {
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
        web = new WebView(this);
        web.setBackgroundColor(FONDO);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings opciones = web.getSettings();
        opciones.setJavaScriptEnabled(true);
        opciones.setDomStorageEnabled(true);
        opciones.setAllowFileAccess(false);
        // Así la app web sabe que ya está instalada (mi_plata/paginas/aplicacion.py).
        opciones.setUserAgentString(
                opciones.getUserAgentString() + " MiFinanzasAPK/" + BuildConfig.VERSION_CODE);
        web.addJavascriptInterface(new Puente(), "Celular");
        web.setWebViewClient(new Navegacion());
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(
                    WebView v, ValueCallback<Uri[]> respuesta, FileChooserParams parametros) {
                if (alElegir != null) {
                    alElegir.onReceiveValue(null);
                }
                alElegir = respuesta;
                Intent elegir = new Intent(Intent.ACTION_GET_CONTENT)
                        .addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("*/*");
                if (!lanzar(elegir, ELEGIR)) {
                    alElegir = null;
                    return false;
                }
                return true;
            }
        });
        raiz.addView(web, 0, llenar());
    }

    private void cargar() {
        reintentos = 3;
        mostrarAviso("Abriendo tus finanzas…", "La primera vez del día puede tardar un minuto.", true);
        pedirPagina();
    }

    private void pedirPagina() {
        fallo = false;
        web.loadUrl(enlace);
    }

    private boolean esDeLaApp(Uri uri) {
        Uri propia = Uri.parse(enlace);
        return propia.getScheme().equalsIgnoreCase(uri.getScheme())
                && propia.getEncodedAuthority().equalsIgnoreCase(uri.getEncodedAuthority());
    }

    private void abrirFuera(Uri uri) {
        String tipo = uri.getScheme();
        if (tipo == null || !ENLACES_DE_FUERA.contains(tipo.toLowerCase())) {
            return;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (ActivityNotFoundException e) {
            decir("No hay una app para abrir ese enlace.");
        }
    }

    private class Navegacion extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest pedido) {
            if (!pedido.isForMainFrame() || esDeLaApp(pedido.getUrl())) {
                return false;
            }
            abrirFuera(pedido.getUrl()); // Nada de fuera se abre dentro de la app.
            return true;
        }

        @Override
        public void onPageStarted(WebView v, String url, Bitmap icono) {
            ponerPuente(v, url);
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            ponerPuente(v, url);
            if (!fallo) {
                aviso.setVisibility(View.GONE);
            }
        }

        private void ponerPuente(WebView v, String url) {
            if (url != null && esDeLaApp(Uri.parse(url))) {
                v.evaluateJavascript(puente, null);
            }
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest pedido, WebResourceError error) {
            if (pedido.isForMainFrame()) {
                sinConexion("Revisa tu internet y vuelve a intentar.");
            }
        }

        @Override
        public void onReceivedHttpError(WebView v, WebResourceRequest pedido, WebResourceResponse r) {
            if (pedido.isForMainFrame()) {
                sinConexion("El servidor no respondió bien (" + r.getStatusCode() + "). Espera un momento.");
            }
        }

        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detalle) {
            raiz.removeView(v); // Android cerró la página por falta de memoria: se abre otra vez.
            v.destroy();
            crearWeb();
            cargar();
            return true;
        }
    }

    // -------- LO QUE PIDE LA PÁGINA (assets/puente.js) --------
    private class Puente {
        @JavascriptInterface
        public void guardar(String nombre, String tipo, String base64) {
            try (OutputStream salida = new FileOutputStream(pendiente())) {
                salida.write(Base64.decode(base64, Base64.DEFAULT));
            } catch (IOException | IllegalArgumentException e) {
                runOnUiThread(() -> decir("No se pudo preparar el archivo."));
                return;
            }
            Intent crear = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(tipoDe(nombre))
                    .putExtra(Intent.EXTRA_TITLE, nombre);
            runOnUiThread(() -> lanzar(crear, GUARDAR));
        }

        @JavascriptInterface
        public void compartir(String texto) {
            Intent enviar = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, texto);
            runOnUiThread(() -> startActivity(Intent.createChooser(enviar, "Compartir")));
        }

        @JavascriptInterface
        public void copiar(String texto) {
            runOnUiThread(() -> getSystemService(ClipboardManager.class)
                    .setPrimaryClip(ClipData.newPlainText("Mi Finanzas", texto)));
        }

        @JavascriptInterface
        public void abrir(String url) {
            runOnUiThread(() -> abrirFuera(Uri.parse(url)));
        }
    }

    private static String tipoDe(String nombre) {
        String n = nombre.toLowerCase();
        return n.endsWith(".pdf") ? "application/pdf"
                : n.endsWith(".csv") ? "text/csv"
                : n.endsWith(".json") ? "application/json"
                : "application/octet-stream";
    }

    private File pendiente() {
        return new File(getCacheDir(), "por-guardar");
    }

    private boolean lanzar(Intent intent, int codigo) {
        try {
            startActivityForResult(intent, codigo);
            return true;
        } catch (ActivityNotFoundException e) {
            decir("Tu celular no tiene una app de archivos.");
            return false;
        }
    }

    @Override
    protected void onActivityResult(int codigo, int resultado, Intent datos) {
        super.onActivityResult(codigo, resultado, datos);
        Uri uri = resultado == RESULT_OK && datos != null ? datos.getData() : null;
        if (codigo == ELEGIR && alElegir != null) {
            alElegir.onReceiveValue(uri == null ? null : new Uri[] {uri});
            alElegir = null;
        } else if (codigo == GUARDAR) {
            if (uri != null) {
                try (InputStream entrada = new FileInputStream(pendiente());
                        OutputStream salida = getContentResolver().openOutputStream(uri)) {
                    copiarTodo(entrada, salida);
                    decir("Archivo guardado.");
                } catch (IOException | RuntimeException e) {
                    decir("No se pudo guardar el archivo.");
                }
            }
            pendiente().delete(); // Tiene tus gastos: no se deja copia dentro de la app.
        }
    }

    private static void copiarTodo(InputStream entrada, OutputStream salida) throws IOException {
        byte[] parte = new byte[8192];
        int leidos;
        while ((leidos = entrada.read(parte)) > 0) {
            salida.write(parte, 0, leidos);
        }
    }

    private String leerPuente() {
        try (InputStream entrada = getAssets().open("puente.js")) {
            ByteArrayOutputStream salida = new ByteArrayOutputStream();
            copiarTodo(entrada, salida);
            return new String(salida.toByteArray(), StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new IllegalStateException(e); // Viene dentro del APK: no puede faltar.
        }
    }

    // -------- AVISOS SOBRE LA PÁGINA --------
    private void mostrarAviso(String titulo, String detalle, boolean cargando) {
        aviso.removeAllViews();
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.logo);
        logo.setAdjustViewBounds(true);
        aviso.addView(logo, new LinearLayout.LayoutParams(dp(260), ViewGroup.LayoutParams.WRAP_CONTENT));
        agregarTexto(titulo, 19, Color.WHITE, 26);
        agregarTexto(detalle, 14, Color.rgb(169, 184, 220), 8);
        if (cargando) {
            aviso.addView(new ProgressBar(this), separado(24));
        }
        aviso.setVisibility(View.VISIBLE);
    }

    private void sinConexion(String detalle) {
        fallo = true;
        if (reintentos > 0) { // Al salir de un ascensor o encender el celular, la red tarda un poco.
            reintentos--;
            aviso.postDelayed(this::pedirPagina, 2500);
            return;
        }
        mostrarAviso("No se pudo abrir la app", detalle, false);
        agregarBoton("Reintentar", this::cargar);
        if (BuildConfig.ENLACE.isEmpty()) {
            agregarBoton("Cambiar enlace", () -> pedirEnlace(enlace));
        }
    }

    private void pedirEnlace(String actual) {
        mostrarAviso("Escribe el enlace de tu app",
                "Es la dirección que usas en el navegador. Solo se pide una vez.", false);
        EditText campo = new EditText(this);
        campo.setHint("https://mi-app.onrender.com");
        campo.setText(actual);
        campo.setSingleLine();
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        aviso.addView(campo, separado(18));
        agregarBoton("Abrir", () -> {
            String nuevo = limpiar(campo.getText().toString());
            if (nuevo == null) {
                decir("Ese enlace no es válido.");
                return;
            }
            enlace = nuevo;
            ajustes.edit().putString("enlace", nuevo).apply();
            campo.clearFocus();
            cargar();
        });
    }

    /** Deja solo https://servidor, o null si no es un enlace. */
    private static String limpiar(String escrito) {
        String texto = escrito.trim();
        if (!texto.contains("://")) {
            texto = "https://" + texto;
        }
        Uri uri = Uri.parse(texto);
        String servidor = uri.getEncodedAuthority();
        boolean valido = servidor != null && servidor.matches("[A-Za-z0-9-]+(\\.[A-Za-z0-9-]+)+");
        return valido ? "https://" + servidor.toLowerCase() : null;
    }

    private void agregarTexto(String valor, int tamano, int color, int arriba) {
        TextView texto = new TextView(this);
        texto.setText(valor);
        texto.setTextSize(tamano);
        texto.setTextColor(color);
        texto.setGravity(Gravity.CENTER);
        aviso.addView(texto, separado(arriba));
    }

    private void agregarBoton(String valor, Runnable accion) {
        Button boton = new Button(this);
        boton.setText(valor);
        boton.setAllCaps(false);
        boton.setTextColor(Color.WHITE);
        boton.setBackgroundTintList(ColorStateList.valueOf(Color.rgb(47, 123, 255)));
        boton.setOnClickListener(v -> accion.run());
        aviso.addView(boton, separado(16));
    }

    private LinearLayout.LayoutParams separado(int arriba) {
        LinearLayout.LayoutParams medidas = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        medidas.topMargin = dp(arriba);
        return medidas;
    }

    // -------- PANTALLA --------
    private void respetarBarrasYTeclado() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            return; // Antes de Android 11 basta con adjustResize.
        }
        getWindow().setDecorFitsSystemWindows(false);
        raiz.setOnApplyWindowInsetsListener((v, bordes) -> {
            Insets i = bordes.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            v.setPadding(i.left, i.top, i.right, i.bottom);
            return WindowInsets.CONSUMED;
        });
    }

    @Override
    public void onBackPressed() {
        long ahora = SystemClock.elapsedRealtime();
        if (ahora - ultimoAtras < 2000) {
            moveTaskToBack(true); // No se cierra, para no tener que entrar de nuevo.
            return;
        }
        ultimoAtras = ahora;
        decir("Toca atrás otra vez para salir.");
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }

    private void decir(String mensaje) {
        Toast.makeText(this, mensaje, Toast.LENGTH_SHORT).show();
    }

    private int dp(int valor) {
        return Math.round(valor * getResources().getDisplayMetrics().density);
    }

    private static FrameLayout.LayoutParams llenar() {
        return new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
    }
}
