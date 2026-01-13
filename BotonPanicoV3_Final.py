from machine import Pin, UART, PWM
import utime

# Configuración del hardware
BUTTON_PIN = 15  # Pin del botón (ajusta según tu conexión)
UART_TX = 4      # Pin TX del Pico conectado a RX del SIM800C
UART_RX = 5      # Pin RX del Pico conectado a TX del SIM800C
UART_ID = 1      # UART1
PWR_PIN = 16     # Pin conectado al PWR del SIM800C (ajusta si usas otro)

# Pines del LED RGB (ajusta según tu conexión)
LED_RED_PIN = 10    # Pin para LED rojo
LED_GREEN_PIN = 11  # Pin para LED verde
LED_BLUE_PIN = 12   # Pin para LED azul

# Número de teléfono de emergencia (MODIFICA ESTE NÚMERO)
EMERGENCY_NUMBER = "+527446969923"  # Cambia por el número real

# Configuración del botón con pull-up interno
button = Pin(BUTTON_PIN, Pin.IN, Pin.PULL_UP)

# Configuración del pin de encendido del SIM800C
pwr_key = Pin(PWR_PIN, Pin.OUT)
pwr_key.value(1)  # Estado inicial en alto

# Configuración del UART para comunicación con SIM800C
uart = UART(UART_ID, baudrate=9600, tx=Pin(UART_TX), rx=Pin(UART_RX))

# Configuración del LED RGB con PWM para control de intensidad
led_red = PWM(Pin(LED_RED_PIN))
led_green = PWM(Pin(LED_GREEN_PIN))
led_blue = PWM(Pin(LED_BLUE_PIN))

# Configurar frecuencia PWM
led_red.freq(1000)
led_green.freq(1000)
led_blue.freq(1000)

# Variables de control
last_press_time = 0
debounce_delay = 500  # milisegundos
led_state = "off"
last_blink_time = 0
blink_state = False

def set_led_color(red, green, blue):
    """Establece el color del LED RGB (valores 0-65535)"""
    led_red.duty_u16(red)
    led_green.duty_u16(green)
    led_blue.duty_u16(blue)

def led_off():
    """Apaga el LED"""
    global led_state
    set_led_color(0, 0, 0)
    led_state = "off"

def led_red_solid():
    """LED rojo sólido (sin señal o sin saldo)"""
    global led_state
    set_led_color(65535, 0, 0)
    led_state = "red"

def led_red_blink_error():
    """LED rojo parpadeante por 2 segundos (error de conexión)"""
    global led_state
    led_state = "red_error"
    for i in range(4):  # 4 parpadeos en 2 segundos (0.5s cada ciclo)
        set_led_color(65535, 0, 0)  # Encendido
        utime.sleep_ms(250)
        set_led_color(0, 0, 0)      # Apagado
        utime.sleep_ms(250)

def led_green_solid():
    """LED verde sólido (sistema listo)"""
    global led_state
    set_led_color(0, 65535, 0)
    led_state = "green"

def led_blue_blink():
    """LED azul parpadeante (llamada en curso)"""
    global led_state, last_blink_time, blink_state
    led_state = "blue_blink"
    last_blink_time = utime.ticks_ms()
    blink_state = True
    set_led_color(0, 0, 65535)

def update_led_blink():
    """Actualiza el parpadeo del LED azul si está en modo blink"""
    global last_blink_time, blink_state
    
    if led_state == "blue_blink":
        current_time = utime.ticks_ms()
        if utime.ticks_diff(current_time, last_blink_time) > 1500:
            last_blink_time = current_time
            blink_state = not blink_state
            if blink_state:
                set_led_color(0, 0, 65535)  # Azul encendido
            else:
                set_led_color(0, 0, 0)      # Apagado

def send_at_command(command, wait_time=1000):
    """Envía un comando AT y espera respuesta"""
    uart.write(command + '\r\n')
    utime.sleep_ms(wait_time)
    
    response = ""
    if uart.any():
        response = uart.read().decode('utf-8', 'ignore')
    
    return response

def power_on_sim800c():
    """Enciende el módulo SIM800C mediante pulso en PWR"""
    print("Encendiendo SIM800C...")
    pwr_key.value(0)
    utime.sleep(1)
    pwr_key.value(1)
    utime.sleep(3)

def init_sim800c():
    """Inicializa y verifica el módulo SIM800C (versión simplificada)"""
    print("Inicializando módulo...")
    
    led_off()
    power_on_sim800c()
    
    # Verifica comunicación básica
    response = send_at_command("AT", 1000)
    if not response or response.strip() == "":
        print("❌ Sin comunicación UART")
        return False
    
    send_at_command("ATE0", 500)  # Desactiva eco
    
    # Verifica SIM
    response = send_at_command("AT+CPIN?", 1000)
    if "READY" not in response:
        print("❌ SIM no lista")
        return False
    
    print("✅ SIM detectada")
    
    # Verifica señal básica
    response = send_at_command("AT+CSQ", 1000)
    if "+CSQ:" in response:
        try:
            signal = int(response.split("+CSQ:")[1].split(",")[0].strip())
            if signal == 0 or signal == 99:
                print("❌ Sin señal")
                return False
            print(f"✅ Señal: {signal}/31")
        except:
            return False
    
    # Intenta registro en red (máximo 10 intentos rápidos)
    print("Buscando red...")
    for i in range(10):
        response = send_at_command("AT+CREG?", 1000)
        
        if "+CREG: 0,1" in response or "+CREG: 0,5" in response:
            print("✅ Registrado en red")
            led_green_solid()
            return True
        
        utime.sleep(1)
    
    print("❌ No se pudo registrar")
    return False

def make_call(phone_number):
    """Realiza una llamada al número especificado"""
    print(f"Llamando a {phone_number}...")
    
    led_blue_blink()
    
    command = f"ATD{phone_number};"
    response = send_at_command(command, 3000)
    
    if "OK" in response:
        print("✅ Llamada iniciada")
        start_time = utime.ticks_ms()
        while utime.ticks_diff(utime.ticks_ms(), start_time) < 30000:
            update_led_blink()
            utime.sleep_ms(50)
        hang_up()
        led_green_solid()
        return True
    else:
        print("❌ Error al llamar")
        led_green_solid()
        return False

def hang_up():
    """Cuelga la llamada activa"""
    print("Colgando...")
    send_at_command("ATH", 1000)

def button_pressed():
    """Verifica si el botón fue presionado (con anti-rebote)"""
    global last_press_time
    
    if button.value() == 0:
        current_time = utime.ticks_ms()
        if utime.ticks_diff(current_time, last_press_time) > debounce_delay:
            last_press_time = current_time
            return True
    return False

# Programa principal
def main():
    print("=== Sistema de Botón de Pánico ===")
    print(f"Emergencia: {EMERGENCY_NUMBER}")
    
    led_off()
    
    # Intenta inicializar en loop hasta que funcione
    while True:
        if init_sim800c():
            print("✅ Sistema listo")
            print("-" * 40)
            break
        else:
            print("⚠️ Reintentando en 2 segundos...")
            led_red_blink_error()  # Parpadea rojo por 2 segundos
            # Ya pasaron 2 segundos con el parpadeo, reintentar inmediatamente
    
    # Loop principal
    while True:
        if button_pressed():
            print("\n¡BOTÓN DE PÁNICO ACTIVADO!")
            print("=" * 40)
            
            make_call(EMERGENCY_NUMBER)
            
            print("=" * 40)
            print("Sistema listo\n")
        
        update_led_blink()
        utime.sleep_ms(50)

# Ejecuta el programa
if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDetenido por usuario")
        hang_up()
        led_off()
    except Exception as e:
        print(f"Error: {e}")
        hang_up()
        led_red_solid()