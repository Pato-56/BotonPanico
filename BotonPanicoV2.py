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
    
    print(f"Comando: {command}")
    print(f"Respuesta: {response}")
    return response

def power_on_sim800c():
    """Enciende el módulo SIM800C mediante pulso en PWR"""
    print("Enviando pulso de encendido al SIM800C...")
    pwr_key.value(0)  # Pulso bajo
    utime.sleep(1)    # Mantener durante 1 segundo
    pwr_key.value(1)  # Volver a alto
    print("Esperando que el módulo inicie...")
    utime.sleep(3)    # Esperar a que el módulo arranque completamente
    print("✅ Secuencia de encendido completada")
    print("   Observa el LED del módulo:")
    print("   - Debe comenzar a parpadear")
    print("   - 1 parpadeo/segundo = Buscando red")
    print("   - 1 parpadeo/3 segundos = Registrado en red")

def check_balance():
    """Verifica si hay saldo (comando específico del operador)"""
    print("\n[EXTRA] Verificando saldo...")
    # Este comando varía según el operador. Ejemplos:
    # Telcel: *133#
    # Movistar: *133#
    # AT&T: *133#
    
    # Nota: La verificación de saldo puede no funcionar con comandos AT estándar
    # Aquí asumimos que si puede registrarse en la red, tiene saldo básico
    response = send_at_command("AT+CUSD=1,\"*133#\"", 5000)
    
    # Si no hay respuesta o error, asumimos que hay saldo
    # (La verificación real de saldo es compleja y varía por operador)
    if "ERROR" in response:
        print("⚠️  No se pudo verificar saldo (puede ser normal)")
        return True  # Asumimos que hay saldo
    else:
        print("   Respuesta de saldo recibida")
        return True

def init_sim800c():
    """Inicializa y verifica el módulo SIM800C"""
    print("Inicializando módulo SIM800C...")
    print("=" * 50)
    
    # LED apagado durante inicialización
    led_off()
    
    # Enciende el módulo
    power_on_sim800c()
    
    # Espera adicional para estabilización
    utime.sleep(2)
    
    # === DIAGNÓSTICO 1: Comunicación UART ===
    print("\n[1/5] Verificando comunicación UART...")
    response = send_at_command("AT", 1000)
    if not response or response.strip() == "":
        print("❌ ERROR CRÍTICO: No hay comunicación con el módulo")
        print("   Posibles causas:")
        print("   - Pines TX/RX invertidos o mal conectados")
        print("   - Módulo sin alimentación (5V/GND)")
        print("   - Módulo defectuoso")
        led_red_solid()
        return False
    else:
        print("✅ Comunicación UART OK")
    
    # Desactiva eco para respuestas más limpias
    send_at_command("ATE0", 1000)
    
    # === DIAGNÓSTICO 2: Tarjeta SIM ===
    print("\n[2/5] Verificando tarjeta SIM...")
    response = send_at_command("AT+CPIN?", 2000)
    if "READY" in response:
        print("✅ Tarjeta SIM detectada y lista")
    elif "SIM PIN" in response:
        print("❌ ERROR: SIM requiere PIN")
        print("   Desactiva el PIN desde un teléfono")
        led_red_solid()
        return False
    elif "NOT INSERTED" in response or "NOT INSERT" in response:
        print("❌ ERROR: No hay tarjeta SIM insertada")
        print("   Verifica que la SIM esté bien colocada")
        led_red_solid()
        return False
    elif "ERROR" in response:
        print("❌ ERROR: Módulo no puede leer la SIM")
        print("   Posibles causas:")
        print("   - SIM mal insertada o sin contacto")
        print("   - SIM de tamaño incorrecto (usa Mini-SIM)")
        print("   - Módulo requiere reinicio")
        print(f"   Respuesta completa: {response}")
        led_red_solid()
        return False
    else:
        print("⚠️  ADVERTENCIA: Estado SIM desconocido")
        print(f"   Respuesta completa: {response}")
        print("   Intenta reiniciar el módulo")
    
    # === DIAGNÓSTICO 3: Calidad de señal ===
    print("\n[3/5] Verificando calidad de señal...")
    response = send_at_command("AT+CSQ", 2000)
    signal_ok = False
    if "+CSQ:" in response:
        parts = response.split("+CSQ:")[1].split(",")[0].strip()
        try:
            signal = int(parts)
            if signal == 0 or signal == 99:
                print(f"❌ Sin señal ({signal})")
                led_red_solid()
                return False
            elif signal < 10:
                print(f"⚠️  Señal muy débil ({signal}/31)")
            elif signal < 15:
                print(f"⚠️  Señal débil ({signal}/31)")
            elif signal < 20:
                print(f"✅ Señal aceptable ({signal}/31)")
            else:
                print(f"✅ Señal excelente ({signal}/31)")
            signal_ok = True
        except:
            print(f"   Respuesta: {response}")
            led_red_solid()
            return False
    
    if not signal_ok:
        led_red_solid()
        return False
    
    # === DIAGNÓSTICO 4: Operador de red ===
    print("\n[4/5] Identificando operador...")
    response = send_at_command("AT+COPS?", 3000)
    if "+COPS:" in response:
        print(f"   {response}")
    
    # === DIAGNÓSTICO 5: Registro en red ===
    print("\n[5/5] Esperando registro en red 2G...")
    for i in range(5):
        response = send_at_command("AT+CREG?", 2000)
        
        if "+CREG: 0,1" in response:
            print("✅ ¡Registrado en red local!")
            # Verifica saldo (opcional)
            check_balance()
            print("=" * 50)
            led_green_solid()  # LED verde = sistema listo
            return True
        elif "+CREG: 0,5" in response:
            print("✅ ¡Registrado en red roaming!")
            check_balance()
            print("=" * 50)
            led_green_solid()  # LED verde = sistema listo
            return True
        elif "+CREG: 0,2" in response:
            print(f"   Buscando red... intento {i+1}/5")
        elif "+CREG: 0,3" in response:
            print("❌ ERROR: Registro denegado por la red")
            print("   Verifica que tu SIM tenga servicio activo")
            led_red_solid()
            return False
        elif "+CREG: 0,0" in response:
            print(f"   Sin red disponible... intento {i+1}/5")
        else:
            print(f"   Esperando registro... intento {i+1}/5")
        
        utime.sleep(2)
    
    print("\n❌ ERROR: No se pudo registrar en la red 2G")
    print("   Posibles causas:")
    print("   - No hay cobertura 2G en tu zona")
    print("   - Operador sin servicio 2G activo")
    print("   - Antena no conectada o defectuosa")
    print("   - Tarjeta SIM sin servicio de voz")
    print("=" * 50)
    led_red_solid()
    return False

def make_call(phone_number):
    """Realiza una llamada al número especificado"""
    print(f"Realizando llamada a {phone_number}...")
    
    # LED azul parpadeante durante la llamada
    led_blue_blink()
    
    # Realiza la llamada
    command = f"ATD{phone_number};"
    response = send_at_command(command, 3000)
    
    if "OK" in response:
        print("Llamada iniciada correctamente")
        # Mantiene la llamada durante 30 segundos
        start_time = utime.ticks_ms()
        while utime.ticks_diff(utime.ticks_ms(), start_time) < 30000:
            update_led_blink()  # Actualiza el parpadeo
            utime.sleep_ms(50)
        # Cuelga la llamada
        hang_up()
        # Vuelve a LED verde
        led_green_solid()
        return True
    else:
        print("Error al iniciar llamada")
        led_green_solid()  # Vuelve a verde aunque falle
        return False

def hang_up():
    """Cuelga la llamada activa"""
    print("Colgando llamada...")
    send_at_command("ATH", 1000)

def button_pressed():
    """Verifica si el botón fue presionado (con anti-rebote)"""
    global last_press_time
    
    if button.value() == 0:  # Botón presionado (pull-up, activo bajo)
        current_time = utime.ticks_ms()
        if utime.ticks_diff(current_time, last_press_time) > debounce_delay:
            last_press_time = current_time
            return True
    return False

# Programa principal
def main():
    print("=== Sistema de Botón de Pánico con LED RGB ===")
    print(f"Número de emergencia: {EMERGENCY_NUMBER}")
    print("Inicializando...")
    
    # LED apagado al inicio
    led_off()
    
    # Inicializa el módulo SIM800C
    if not init_sim800c():
        print("Error crítico: No se pudo inicializar el módulo")
        print("LED ROJO indica: Sin señal o problema con SIM")
        # Mantiene LED rojo y sale
        while True:
            utime.sleep(1)
        return
    
    print("\n¡Sistema listo!")
    print("LED VERDE indica: Sistema listo para llamadas")
    print("Presiona el botón para realizar la llamada de emergencia")
    print("-" * 50)
    
    # Loop principal
    while True:
        if button_pressed():
            print("\n¡BOTÓN DE PÁNICO ACTIVADO!")
            print("=" * 50)
            
            # Realiza la llamada (LED azul parpadeante)
            make_call(EMERGENCY_NUMBER)
            
            print("=" * 50)
            print("Sistema listo nuevamente\n")
        
        # Actualiza parpadeo si está en modo llamada
        update_led_blink()
        utime.sleep_ms(50)  # Pequeña pausa para no saturar el CPU

# Ejecuta el programa
if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nPrograma detenido por el usuario")
        hang_up()  # Asegura colgar cualquier llamada activa
        led_off()  # Apaga el LED
    except Exception as e:
        print(f"Error: {e}")
        hang_up()
        led_red_solid()  # LED rojo en caso de error