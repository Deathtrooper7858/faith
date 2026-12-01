package org.deathtrooper.faith;

import android.content.Context;
import android.hardware.input.InputManager;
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

public class MainActivity extends BridgeActivity implements InputManager.InputDeviceListener {
    private final Object gpLock = new Object();
    private final float[] gpAxes = new float[4];
    private final int[] gpKeyButtons = new int[16];
    private final int[] gpAxisButtons = new int[16];
    private String gpName = "";
    private int gpDeviceId = -1;
    private InputManager inputManager;
    private boolean gamepadBridgeAttached = false;

    private boolean isRealGamepad(InputDevice dev) {
        if (dev == null || dev.isVirtual()) return false;
        int src = dev.getSources();
        boolean hasGp = (src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD;
        // Mandos como DualShock 4 / DualSense exponen SOURCE_TOUCHPAD o SOURCE_MOUSE junto a SOURCE_GAMEPAD
        if (hasGp) return true;

        if ((src & InputDevice.SOURCE_TOUCHSCREEN) == InputDevice.SOURCE_TOUCHSCREEN
                || (src & InputDevice.SOURCE_STYLUS) == InputDevice.SOURCE_STYLUS) {
            return false;
        }
        boolean hasJoy = (src & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK;
        if (hasJoy) {
            boolean hasAxes = dev.getMotionRange(MotionEvent.AXIS_X) != null
                    && dev.getMotionRange(MotionEvent.AXIS_Y) != null;
            if (!hasAxes) return false;
            try {
                boolean[] keys = dev.hasKeys(
                        KeyEvent.KEYCODE_BUTTON_A,
                        KeyEvent.KEYCODE_BUTTON_B,
                        KeyEvent.KEYCODE_BUTTON_1,
                        KeyEvent.KEYCODE_BUTTON_2,
                        KeyEvent.KEYCODE_DPAD_CENTER,
                        KeyEvent.KEYCODE_DPAD_UP
                );
                for (boolean k : keys) {
                    if (k) return true;
                }
                return (src & InputDevice.SOURCE_MOUSE) != InputDevice.SOURCE_MOUSE;
            } catch (Exception ignored) {
                return true;
            }
        }
        return false;
    }

    private void resetGamepadStateLocked() {
        gpDeviceId = -1;
        gpName = "";
        Arrays.fill(gpAxes, 0f);
        Arrays.fill(gpKeyButtons, 0);
        Arrays.fill(gpAxisButtons, 0);
    }

    private void selectActiveGamepadLocked() {
        InputDevice active = (gpDeviceId >= 0) ? InputDevice.getDevice(gpDeviceId) : null;
        if (isRealGamepad(active)) {
            if (gpName == null || gpName.isEmpty()) {
                gpName = active.getName();
            }
            return;
        }
        active = null;
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice dev = InputDevice.getDevice(id);
            if (isRealGamepad(dev)) {
                active = dev;
                gpDeviceId = id;
                gpName = dev.getName();
                Arrays.fill(gpAxes, 0f);
                Arrays.fill(gpKeyButtons, 0);
                Arrays.fill(gpAxisButtons, 0);
                break;
            }
        }
        if (active == null) {
            resetGamepadStateLocked();
        }
    }

    private class FaithGamepadBridge {
        @JavascriptInterface
        public String getStateJson() {
            String name;
            float[] axesCopy = new float[4];
            int[] btnsCopy = new int[16];
            synchronized (gpLock) {
                try {
                    selectActiveGamepadLocked();
                } catch (Exception ignored) {
                    resetGamepadStateLocked();
                    return "[]";
                }
                name = gpName;
                if (name == null || name.isEmpty()) return "[]";
                System.arraycopy(gpAxes, 0, axesCopy, 0, 4);
                for (int i = 0; i < 16; i++) {
                    btnsCopy[i] = (gpKeyButtons[i] != 0 || gpAxisButtons[i] != 0) ? 1 : 0;
                }
            }
            String safeName = sanitizeJsonString(name);
            StringBuilder sb = new StringBuilder();
            sb.append("[{\"index\":0,\"id\":\"").append(safeName).append("\",\"axes\":[");
            for (int i = 0; i < 4; i++) {
                if (i > 0) sb.append(",");
                sb.append(axesCopy[i]);
            }
            sb.append("],\"buttons\":[");
            for (int i = 0; i < 16; i++) {
                if (i > 0) sb.append(",");
                sb.append(btnsCopy[i]);
            }
            sb.append("]}]");
            return sb.toString();
        }
    }

    private int mapKeyCodeToBtn(int keyCode, boolean allowBack) {
        switch (keyCode) {
            case KeyEvent.KEYCODE_BUTTON_A:
            case KeyEvent.KEYCODE_BUTTON_1: return 0;
            case KeyEvent.KEYCODE_DPAD_CENTER: return allowBack ? 0 : -1;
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
            case KeyEvent.KEYCODE_DPAD_UP:
            case KeyEvent.KEYCODE_BUTTON_13: return 12;
            case KeyEvent.KEYCODE_DPAD_DOWN:
            case KeyEvent.KEYCODE_BUTTON_14: return 13;
            case KeyEvent.KEYCODE_DPAD_LEFT:
            case KeyEvent.KEYCODE_BUTTON_15: return 14;
            case KeyEvent.KEYCODE_DPAD_RIGHT:
            case KeyEvent.KEYCODE_BUTTON_16: return 15;
            default: return -1;
        }
    }

    private static String sanitizeJsonString(String s) {
        if (s == null) return "";
        StringBuilder out = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\') out.append("\\\\");
            else if (c == '"') out.append("\\\"");
            else if (c == '\n') out.append("\\n");
            else if (c == '\r') out.append("\\r");
            else if (c == '\t') out.append("\\t");
            else if (c < 0x20) out.append(' ');
            else out.append(c);
        }
        return out.toString();
    }

    private void switchGamepadLocked(InputDevice dev) {
        int id = dev.getId();
        if (gpDeviceId != id) {
            gpDeviceId = id;
            gpName = dev.getName();
            Arrays.fill(gpAxes, 0f);
            Arrays.fill(gpKeyButtons, 0);
            Arrays.fill(gpAxisButtons, 0);
        } else if (gpName == null || gpName.isEmpty()) {
            gpName = dev.getName();
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        InputDevice dev = event.getDevice();
        int keyCode = event.getKeyCode();
        int src = event.getSource();
        boolean isGpBtn = KeyEvent.isGamepadButton(keyCode);
        boolean isGpSrc = (src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                || (src & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK;
        boolean realGp = isRealGamepad(dev);
        boolean isDpadOnGamepad = realGp && ((src & InputDevice.SOURCE_DPAD) == InputDevice.SOURCE_DPAD);
        if (realGp || isDpadOnGamepad || (dev != null && !dev.isVirtual() && (isGpBtn || isGpSrc))) {
            boolean allowBack = realGp || (src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD;
            int btn = mapKeyCodeToBtn(keyCode, allowBack);
            if (btn >= 0) {
                synchronized (gpLock) {
                    switchGamepadLocked(dev);
                    gpKeyButtons[btn] = (event.getAction() == KeyEvent.ACTION_DOWN) ? 1 : 0;
                }
                return true;
            }
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        InputDevice dev = event.getDevice();
        int src = event.getSource();
        boolean fromJoyOrGp = (src & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
                || (src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD;
        if (fromJoyOrGp && isRealGamepad(dev)) {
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
            float hx = event.getAxisValue(MotionEvent.AXIS_HAT_X);
            float hy = event.getAxisValue(MotionEvent.AXIS_HAT_Y);
            float lt = Math.max(event.getAxisValue(MotionEvent.AXIS_LTRIGGER), event.getAxisValue(MotionEvent.AXIS_BRAKE));
            float rt = Math.max(event.getAxisValue(MotionEvent.AXIS_RTRIGGER), event.getAxisValue(MotionEvent.AXIS_GAS));
            synchronized (gpLock) {
                switchGamepadLocked(dev);
                gpAxes[0] = Math.abs(lx) > 0.05f ? lx : 0f;
                gpAxes[1] = Math.abs(ly) > 0.05f ? ly : 0f;
                gpAxes[2] = Math.abs(rx) > 0.05f ? rx : 0f;
                gpAxes[3] = Math.abs(ry) > 0.05f ? ry : 0f;
                gpAxisButtons[14] = hx < -0.5f ? 1 : 0;
                gpAxisButtons[15] = hx > 0.5f ? 1 : 0;
                gpAxisButtons[12] = hy < -0.5f ? 1 : 0;
                gpAxisButtons[13] = hy > 0.5f ? 1 : 0;
                gpAxisButtons[6] = lt > 0.35f ? 1 : 0;
                gpAxisButtons[7] = rt > 0.35f ? 1 : 0;
            }
            return true;
        }
        return super.dispatchGenericMotionEvent(event);
    }

    @Override
    public void onInputDeviceAdded(int deviceId) {
        InputDevice dev = InputDevice.getDevice(deviceId);
        if (isRealGamepad(dev)) {
            synchronized (gpLock) {
                gpDeviceId = deviceId;
                gpName = dev.getName();
                Arrays.fill(gpAxes, 0f);
                Arrays.fill(gpKeyButtons, 0);
                Arrays.fill(gpAxisButtons, 0);
            }
        }
    }

    @Override
    public void onInputDeviceRemoved(int deviceId) {
        synchronized (gpLock) {
            if (gpDeviceId == deviceId) {
                resetGamepadStateLocked();
                selectActiveGamepadLocked();
            }
        }
    }

    @Override
    public void onInputDeviceChanged(int deviceId) {
        synchronized (gpLock) {
            if (gpDeviceId == deviceId) {
                InputDevice dev = InputDevice.getDevice(deviceId);
                if (!isRealGamepad(dev)) {
                    resetGamepadStateLocked();
                    selectActiveGamepadLocked();
                } else {
                    gpName = dev.getName();
                }
            }
        }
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
        try {
            inputManager = (InputManager) getSystemService(Context.INPUT_SERVICE);
            if (inputManager != null) {
                inputManager.registerInputDeviceListener(this, null);
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
        synchronized (gpLock) {
            selectActiveGamepadLocked();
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
                if (!gamepadBridgeAttached) {
                    webView.addJavascriptInterface(new FaithGamepadBridge(), "FaithNativeGamepad");
                    gamepadBridgeAttached = true;
                }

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
            if (getBridge() != null && getBridge().getWebView() != null) {
                getBridge().getWebView().requestFocus();
            }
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

    @Override
    public void onDestroy() {
        try {
            if (inputManager != null) {
                inputManager.unregisterInputDeviceListener(this);
            }
        } catch (Exception ignored) {
        }
        super.onDestroy();
    }
}
