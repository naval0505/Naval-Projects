
#include <Arduino.h>
#include "esp_camera.h"
#include <WiFi.h>
#include <HTTPClient.h>
#include "board_config.h"

// ======================================
// Wi-Fi and Receiver Configuration
// ======================================

const char *ssid = "Naval";
const char *password = "naval05245";

const char *receiverURL =
    "http://10.183.6.46:5000/upload";

// Capture an image every 10 seconds
const unsigned long captureInterval = 10000;

unsigned long lastCapture = 0;
unsigned long lastStatus = 0;

bool cameraReady = false;
bool serverStarted = false;
bool wasConnected = false;

void startCameraServer();
void setupLedFlash();

// ======================================
// Camera Initialization
// ======================================

bool initializeCamera() {

  camera_config_t config = {};

  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;

  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;

  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;

  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;

  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;

  // Low-resource camera configuration
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 20;
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

  if (psramFound()) {
    config.fb_location = CAMERA_FB_IN_PSRAM;
    Serial.println("[+] PSRAM detected");
  } else {
    config.fb_location = CAMERA_FB_IN_DRAM;
    Serial.println("[!] PSRAM not detected");
  }

  Serial.println("[*] Initializing camera...");

  esp_err_t err = esp_camera_init(&config);

  if (err != ESP_OK) {
    Serial.printf(
      "[-] Camera initialization failed: 0x%x\n",
      err
    );
    return false;
  }

  Serial.println("[+] Camera initialized successfully");

  // Test image capture
  delay(500);

  camera_fb_t *fb = esp_camera_fb_get();

  if (!fb) {
    Serial.println("[-] Test image capture failed");
    return false;
  }

  Serial.printf(
    "[+] Test image captured: %u bytes\n",
    (unsigned int)fb->len
  );

  esp_camera_fb_return(fb);

  return true;
}

// ======================================
// Wi-Fi Initialization
// ======================================

void connectWiFi() {

  // Disable any previous Wi-Fi mode
  WiFi.mode(WIFI_OFF);
  delay(500);

  // Station mode only: no ESP32 hotspot
  WiFi.mode(WIFI_STA);

  WiFi.setAutoReconnect(true);
  WiFi.setSleep(false);

  Serial.print("[*] Connecting to: ");
  Serial.println(ssid);

  WiFi.begin(ssid, password);

  unsigned long started = millis();

  while (WiFi.status() != WL_CONNECTED &&
         millis() - started < 30000) {

    delay(500);
    Serial.print(".");
  }

  Serial.println();

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println(
      "[!] Connection pending. Waiting for WiFi."
    );
  }
}

// ======================================
// Display Network Information
// ======================================

void printNetworkInfo() {

  Serial.println("============================");
  Serial.println("[+] WiFi connected");

  Serial.print("SSID: ");
  Serial.println(WiFi.SSID());

  Serial.print("ESP32 IP: ");
  Serial.println(WiFi.localIP());

  Serial.print("Gateway: ");
  Serial.println(WiFi.gatewayIP());

  Serial.print("Subnet mask: ");
  Serial.println(WiFi.subnetMask());

  Serial.print("MAC address: ");
  Serial.println(WiFi.macAddress());

  Serial.print("Signal strength: ");
  Serial.print(WiFi.RSSI());
  Serial.println(" dBm");

  Serial.print("Camera URL: http://");
  Serial.println(WiFi.localIP());

  Serial.print("Receiver URL: ");
  Serial.println(receiverURL);

  Serial.println("============================");
}

// ======================================
// Capture and Transmit Image
// ======================================

void captureAndSend() {

  if (!cameraReady) {
    Serial.println("[-] Camera unavailable");
    return;
  }

  if (WiFi.status() != WL_CONNECTED) {
    return;
  }

  camera_fb_t *fb = esp_camera_fb_get();

  if (!fb) {
    Serial.println("[-] Image capture failed");
    return;
  }

  Serial.printf(
    "[+] Captured image: %u bytes\n",
    (unsigned int)fb->len
  );

  WiFiClient client;
  HTTPClient http;

  if (http.begin(client, receiverURL)) {

    http.setConnectTimeout(3000);
    http.setTimeout(5000);

    http.addHeader(
      "Content-Type",
      "image/jpeg"
    );

    http.addHeader(
      "X-Device-ID",
      "ESP32-CAM-LAB"
    );

    int responseCode = http.POST(
      fb->buf,
      fb->len
    );

    Serial.print("[*] HTTP response: ");
    Serial.println(responseCode);

    if (responseCode >= 200 &&
        responseCode < 300) {

      Serial.println(
        "[+] Image delivered successfully"
      );

    } else if (responseCode < 0) {

      Serial.print("[-] Connection error: ");
      Serial.println(
        HTTPClient::errorToString(responseCode)
      );

    } else {

      Serial.println(
        "[-] Receiver rejected the image"
      );
    }

    http.end();

  } else {

    Serial.println(
      "[-] Could not initialize HTTP client"
    );
  }

  esp_camera_fb_return(fb);
}

// ======================================
// Setup
// ======================================

void setup() {

  Serial.begin(115200);
  delay(1000);

  Serial.println();
  Serial.println("============================");
  Serial.println("  ESP32-CAM IoT Security Lab");
  Serial.println("  Independent Wireless Camera");
  Serial.println("============================");

  cameraReady = initializeCamera();

  if (cameraReady) {

#if defined(LED_GPIO_NUM)
    setupLedFlash();
#endif

  }

  // Connect even if camera initialization fails
  connectWiFi();

  Serial.println("[*] Setup completed");
}

// ======================================
// Main Loop
// ======================================

void loop() {

  unsigned long now = millis();

  // Allow ESP32 automatic Wi-Fi reconnection
  if (WiFi.status() != WL_CONNECTED) {

    wasConnected = false;

    if (now - lastStatus >= 10000) {

      lastStatus = now;

      Serial.print("[!] Waiting for WiFi. Status: ");
      Serial.println(WiFi.status());
    }

    delay(500);
    return;
  }

  // Print details after connection/reconnection
  if (!wasConnected) {

    wasConnected = true;
    printNetworkInfo();
  }

  // Start camera website once
  if (cameraReady && !serverStarted) {

    startCameraServer();

    serverStarted = true;

    Serial.println("[+] Camera web server started");
  }

  // Periodically capture and send an image
  if (cameraReady &&
      now - lastCapture >= captureInterval) {

    lastCapture = now;

    captureAndSend();
  }

  delay(100);
}
