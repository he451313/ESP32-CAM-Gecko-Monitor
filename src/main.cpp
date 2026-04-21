#include <stdio.h>
#include <string.h>
#include "esp_camera.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "esp_log.h"

void init_camera() {
    camera_config_t config;
    config.ledc_channel = LEDC_CHANNEL_0;
    config.ledc_timer = LEDC_TIMER_0;
    config.pin_d0 = 5; config.pin_d1 = 18; config.pin_d2 = 19; config.pin_d3 = 21;
    config.pin_d4 = 36; config.pin_d5 = 39; config.pin_d6 = 34; config.pin_d7 = 35;
    config.pin_xclk = 0; config.pin_pclk = 22; config.pin_vsync = 25; config.pin_href = 23;
    config.pin_sccb_sda = 26; config.pin_sccb_scl = 27;
    config.pin_pwdn = 32; config.pin_reset = -1;
    config.xclk_freq_hz = 10000000; 
    
    // 設定為彩色 JPEG，解析度 QVGA (320x240) 體積小且夠清晰
    config.pixel_format = PIXFORMAT_JPEG; 
    config.frame_size = FRAMESIZE_VGA; 
    config.jpeg_quality = 12; // 壓縮率，數字越小畫質越好但檔案越大。15 是很好的平衡
    config.fb_count = 2; 
    config.fb_location = CAMERA_FB_IN_PSRAM;

    esp_camera_init(&config);
}

extern "C" void app_main(void) {
    esp_log_level_set("*", ESP_LOG_NONE); 

    uart_config_t uart_config = {};
    uart_config.baud_rate = 921600; // 【重要修改】提升速率以支援連續畫面串流
    uart_config.data_bits = UART_DATA_8_BITS;
    uart_config.parity = UART_PARITY_DISABLE;
    uart_config.stop_bits = UART_STOP_BITS_1;
    uart_config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    uart_config.source_clk = UART_SCLK_DEFAULT;
    
    uart_driver_install(UART_NUM_0, 4096, 0, 0, NULL, 0); // 加大 Buffer
    uart_param_config(UART_NUM_0, &uart_config);

    init_camera();
    vTaskDelay(pdMS_TO_TICKS(1000)); // 等待相機暖機

    while (true) {
        camera_fb_t * fb = esp_camera_fb_get();
        if (fb) {
            const uart_port_t uart_num = UART_NUM_0;
            // 保持原版通訊格式
            uart_write_bytes(uart_num, "==IMG_START==", 13);
            char size_str[32];
            int len = sprintf(size_str, "%u\n", fb->len); 
            uart_write_bytes(uart_num, size_str, len);
            uart_write_bytes(uart_num, (const char*)fb->buf, fb->len);
            uart_write_bytes(uart_num, "==IMG_END==", 11);
            
            esp_camera_fb_return(fb);
        }
        vTaskDelay(pdMS_TO_TICKS(10)); // 給系統一點呼吸空間
    }
}