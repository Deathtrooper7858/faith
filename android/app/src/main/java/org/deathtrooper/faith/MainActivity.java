package org.deathtrooper.faith;

import android.os.Build;
import android.os.Bundle;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import com.getcapacitor.BridgeActivity;

import java.util.Arrays;

public class MainActivity extends BridgeActivity {
    private final float[] gpAxes = new float[4];
    private final int[] gpButtons = new int[16];
    private volatile String gpName = "";
    private volatile int gpDeviceId = -1;

    private boolean isRealGamepad(InputDevice dev) {
        if (dev == null || dev.isVirtual()) return false;
        int src = dev.getSources();
        if ((src & InputDevice.SOURCE_TOUCHSCREEN) == InputDevice.SOURCE_TOUCHSCREEN
                || (src & InputDevice.SOURCE_STYLUS) == InputDevice.SOURCE_STYLUS
                || (src & InputDevice.SOURCE_MOUSE) == InputDevice.SOURCE_MOUSE) {
            return false;
        }
        boolean hasGp = (src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD;
        if (hasGp) return true;
        boolean hasJoy = (src & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK;
        if (hasJoy) {
            boolean hasAxes = dev.getMotionRange(MotionEvent.AXIS_X) != null
                    && dev.getMotionRange(MotionEvent.AXIS_Y) != null;
            if (!hasAxes) return false;
            try {
                boolean[] keys = dev.hasKeys(KeyEvent.KEYCODE_BUTTON_A, KeyEvent.KEYCODE_BUTTON_B, KeyEvent.KEYCODE_DPAD_CENTER);
                return keys[0] || keys[1] || keys[2];
            } catch (Exception ignored) {
                return true;
            }
        }
        return false;
    }

    private void resetGamepadState() {
        gpDeviceId = -1;
        gpName = "";
        Arrays.fill(gpAxes, 0f);
        Arrays.fill(gpButtons, 0);
    }

    private class FaithGamepadBridge {
        @JavascriptInterface
        public String getStateJson() {
            try {
                InputDevice active = (gpDeviceId >= 0) ? InputDevice.getDevice(gpDeviceId) : null;
                if (!isRealGamepad(active)) {
                    active = null;
                    for (int id : InputDevice.getDeviceIds()) {
                        InputDevice dev = InputDevice.getDevice(id);
                        if (isRealGamepad(dev)) {
                            active = dev;
                            gpDeviceId = id;
                            gpName = dev.getName();
                            break;
                        }
                    }
                    if (active == null) {
                        resetGamepadState();
                        return "[]";
                    }
                }
            } catch (Exception ignored) {
                resetGamepadState();
                return "[]";
            }
            String name = gpName;
            if (name == null || name.isEmpty()) return "[]";
            String safeName = name.replace("\\", "\\\\").replace("\"", "\\\"");
            StringBuilder sb = new StringBuilder();
            sb.append("[{\"index\":0,\"id\":\"").append(safeName).append("\",\"axes\":[");
            for (int i = 0; i < 4; i++) {
                if (i > 0) sb.append(",");
                sb.append(gpAxes[i]);
            }
            sb.append("],\"buttons\":[");
            for (int i = 0; i < 16; i++) {
                if (i > 0) sb.append(",");
                sb.append(gpButtons[i]);
            }
            sb.append("]}]");
            return sb.toString();
        }
    }

    private int mapKeyCodeToBtn(int keyCode, boolean allowBack) {
        switch (keyCode) {
            case KeyEvent.KEYCODE_BUTTON_A:
            case KeyEvent.KEYCODE_BUTTON_1: return 0;
            case KeyEvent.KEYCODE_BUTTON_B:
            case KeyEvent.KEYCODE_BUTTON_2: return 1;
            case KeyEvent.KEYCODE_BACK: return allowBack ? 1 : -1;
            case KeyEvent.KEYCODE_BUTTON_X:
            case KeyEvent.KEYCODE_BUTTON_3: return 2;
            case KeyEvent.KEYCODE_BUTTON_Y:
            case KeyEvent.KEYCODE_BUTTON_4: return 3;
            case KeyEvent.KEYCODE_BUTTON_L1:
            case KeyEvent.KEYCODE_BUTTON_5: return 4;
            case KeyEvent.KEYCODE_BUTTON_R1:
            case KeyEvent.KEYCODE_BUTTON_6: return 5;
            case KeyEvent.KEYCODE_BUTTON_L2:
            case KeyEvent.KEYCODE_BUTTON_7: return 6;
            case KeyEvent.KEYCODE_BUTTON_R2:
            case KeyEvent.KEYCODE_BUTTON_8: return 7;
            case KeyEvent.KEYCODE_BUTTON_SELECT:
            case KeyEvent.KEYCODE_BUTTON_9: return 8;
            case KeyEvent.KEYCODE_BUTTON_START:
            case KeyEvent.KEYCODE_BUTTON_10: return 9;
            case KeyEvent.KEYCODE_BUTTON_THUMBL:
            case KeyEvent.KEYCODE_BUTTON_11: return 10;
            case KeyEvent.KEYCODE_BUTTON_THUMBR:
            case KeyEvent.KEYCODE_BUTTON_12: return 11;
            case KeyEvent.KEYCODE_DPAD_UP: return 12;
            case KeyEvent.KEYCODE_DPAD_DOWN: return 13;
            case KeyEvent.KEYCODE_DPAD_LEFT: return 14;
            case KeyEvent.KEYCODE_DPAD_RIGHT: return 15;
            default: return -1;
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        InputDevice dev = event.getDevice();
        int keyCode = event.getKeyCode();
        int src = event.getSource();
        boolean isGpBtn = KeyEvent.isGamepadButton(keyCode);
        boolean isGpSrc = (src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                || (src & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
                || (src & InputDevice.SOURCE_DPAD) == InputDevice.SOURCE_DPAD;
        if (isRealGamepad(dev) || (dev != null && !dev.isVirtual() && (isGpBtn || isGpSrc))) {
            boolean allowBack = (src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD;
            int btn = mapKeyCodeToBtn(keyCode, allowBack);
            if (btn >= 0) {
                gpDeviceId = dev.getId();
                gpName = dev.getName();
                gpButtons[btn] = (event.getAction() == KeyEvent.ACTION_DOWN) ? 1 : 0;
                return true;
            }
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        InputDevice dev = event.getDevice();
        if (isRealGamepad(dev)) {
            gpDeviceId = dev.getId();
            gpName = dev.getName();
            float lx = event.getAxisValue(MotionEvent.AXIS_X);
            float ly = event.getAxisValue(MotionEvent.AXIS_Y);
            float rx = event.getAxisValue(MotionEvent.AXIS_Z);
            float ry = event.getAxisValue(MotionEvent.AXIS_RZ);
            if (Math.abs(rx) < 0.05f && Math.abs(ry) < 0.05f) {
                float arx = event.getAxisValue(MotionEvent.AXIS_RX);
                float ary = event.getAxisValue(MotionEvent.AXIS_RY);
                if (Math.abs(arx) > 0.05f || Math.abs(ary) > 0.05f) {
                    rx = arx;
                    ry = ary;
                }
            }
            gpAxes[0] = Math.abs(lx) > 0.05f ? lx : 0f;
            gpAxes[1] = Math.abs(ly) > 0.05f ? ly : 0f;
            gpAxes[2] = Math.abs(rx) > 0.05f ? rx : 0f;
            gpAxes[3] = Math.abs(ry) > 0.05f ? ry : 0f;
            float hx = event.getAxisValue(MotionEvent.AXIS_HAT_X);
            float hy = event.getAxisValue(MotionEvent.AXIS_HAT_Y);
            gpButtons[14] = hx < -0.5f ? 1 : 0;
            gpButtons[15] = hx > 0.5f ? 1 : 0;
            gpButtons[12] = hy < -0.5f ? 1 : 0;
            gpButtons[13] = hy > 0.5f ? 1 : 0;
            float lt = Math.max(event.getAxisValue(MotionEvent.AXIS_LTRIGGER), event.getAxisValue(MotionEvent.AXIS_BRAKE));
            float rt = Math.max(event.getAxisValue(MotionEvent.AXIS_RTRIGGER), event.getAxisValue(MotionEvent.AXIS_GAS));
            gpButtons[6] = lt > 0.40f ? 1 : 0;
            gpButtons[7] = rt > 0.40f ? 1 : 0;
            return true;
        }
        return super.dispatchGenericMotionEvent(event);
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                getWindow().getAttributes().layoutInDisplayCutoutMode =
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
        hideSystemUI();
        configureWebView();
    }

    private void configureWebView() {
        try {
            if (getBridge() == null) return;
            WebView webView = getBridge().getWebView();
            if (webView != null) {
                WebSettings settings = webView.getSettings();
                settings.setJavaScriptEnabled(true);
                settings.setMediaPlaybackRequiresUserGesture(false);
                settings.setDomStorageEnabled(true);
                settings.setDatabaseEnabled(true);
                settings.setAllowFileAccess(true);
                settings.setAllowContentAccess(true);
                settings.setRenderPriority(WebSettings.RenderPriority.HIGH);
                settings.setCacheMode(WebSettings.LOAD_DEFAULT);
                webView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
                webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
                webView.setVerticalScrollBarEnabled(false);
                webView.setHorizontalScrollBarEnabled(false);
                webView.setBackgroundColor(0xFF0C0D14);
                webView.setFocusable(true);
                webView.setFocusableInTouchMode(true);
                webView.requestFocus();
                webView.addJavascriptInterface(new FaithGamepadBridge(), "FaithNativeGamepad");

                String ua = settings.getUserAgentString();
                if (ua != null && !ua.contains("FaithAPK")) {
                    settings.setUserAgentString(ua + " FaithAPK/1.0");
                }
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            hideSystemUI();
        }
    }

    private void hideSystemUI() {
        try {
            WindowInsetsControllerCompat controller =
                WindowCompat.getInsetsController(getWindow(), getWindow().getDecorView());
            if (controller != null) {
                controller.hide(WindowInsetsCompat.Type.systemBars());
                controller.setSystemBarsBehavior(
                    WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                );
            }
            View decorView = getWindow().getDecorView();
            decorView.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN
            );
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    @Override
    public void onStart() {
        super.onStart();
        configureWebView();
        hideSystemUI();
    }

    @Override
    public void onResume() {
        super.onResume();
        configureWebView();
        hideSystemUI();
    }
}
