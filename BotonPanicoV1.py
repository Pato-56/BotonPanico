from machine import Pin, UART
import utime

# Configuración del hardware
BUTTON_PIN = 15  # Pin del botón (ajusta según tu conexión)
UART_TX = 4      # Pin TX del Pico conectado a RX del SIM800C
UART_RX = 5      # Pin RX del Pico conectado a TX del SIM800C
UART_ID = 1      # UART1
PWR_PIN = 16     # Pin conectado al PWR del SIM800C (ajusta si usas otro)

# Número de teléfono de emergencia (MODIFICA ESTE NÚMERO)
EMERGENCY_NUMBER = "+521234567890"  # Cambia por el número real

# Configuración del botón con pull-up interno
button = Pin(BUTTON_PIN, Pin.IN, Pin.PULL_UP)

# Configuración del pin de encendido del SIM800C
pwr_key = Pin(PWR_PIN, Pin.OUT)
pwr_key.value(1)  # Estado inicial en alto

# Configuración del UART para comunicación con SIM800C
uart = UART(UART_ID, baudrate=9600, tx=Pin(UART_TX), rx=Pin(UART_RX))

# Variables de control
last_press_time = 0
debounce_delay = 500  # milisegundos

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

def init_sim800c():
    """Inicializa y verifica el módulo SIM800C"""
    print("Inicializando módulo SIM800C...")
    print("=" * 50)
    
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
        return False
    elif "NOT INSERTED" in response or "NOT INSERT" in response:
        print("❌ ERROR: No hay tarjeta SIM insertada")
        print("   Verifica que la SIM esté bien colocada")
        return False
    elif "ERROR" in response:
        print("❌ ERROR: Módulo no puede leer la SIM")
        print("   Posibles causas:")
        print("   - SIM mal insertada o sin contacto")
        print("   - SIM de tamaño incorrecto (usa Mini-SIM)")
        print("   - Módulo requiere reinicio")
        print(f"   Respuesta completa: {response}")
        return False
    else:
        print("⚠️  ADVERTENCIA: Estado SIM desconocido")
        print(f"   Respuesta completa: {response}")
        print("   Intenta reiniciar el módulo")
    
    # === DIAGNÓSTICO 3: Calidad de señal ===
    print("\n[3/5] Verificando calidad de señal...")
    response = send_at_command("AT+CSQ", 2000)
    if "+CSQ:" in response:
        # Extrae valor de señal (formato: +CSQ: valor,error_rate)
        parts = response.split("+CSQ:")[1].split(",")[0].strip()
        try:
            signal = int(parts)
            if signal == 0:
                print("❌ Sin señal (0)")
            elif signal == 99:
                print("❌ Señal no detectada (99)")
            elif signal < 10:
                print(f"⚠️  Señal muy débil ({signal}/31)")
            elif signal < 15:
                print(f"⚠️  Señal débil ({signal}/31)")
            elif signal < 20:
                print(f"✅ Señal aceptable ({signal}/31)")
            else:
                print(f"✅ Señal excelente ({signal}/31)")
        except:
            print(f"   Respuesta: {response}")
    
    # === DIAGNÓSTICO 4: Operador de red ===
    print("\n[4/5] Identificando operador...")
    response = send_at_command("AT+COPS?", 3000)
    if "+COPS:" in response:
        print(f"   {response}")
    
    # === DIAGNÓSTICO 5: Registro en red ===
    print("\n[5/5] Esperando registro en red 2G...")
    for i in range(15):
        response = send_at_command("AT+CREG?", 2000)
        
        if "+CREG: 0,1" in response:
            print("✅ ¡Registrado en red local!")
            print("=" * 50)
            return True
        elif "+CREG: 0,5" in response:
            print("✅ ¡Registrado en red roaming!")
            print("=" * 50)
            return True
        elif "+CREG: 0,2" in response:
            print(f"   Buscando red... intento {i+1}/15")
        elif "+CREG: 0,3" in response:
            print("❌ ERROR: Registro denegado por la red")
            print("   Verifica que tu SIM tenga servicio activo")
            return False
        elif "+CREG: 0,0" in response:
            print(f"   Sin red disponible... intento {i+1}/15")
        else:
            print(f"   Esperando registro... intento {i+1}/15")
        
        utime.sleep(2)
    
    print("\n❌ ERROR: No se pudo registrar en la red 2G")
    print("   Posibles causas:")
    print("   - No hay cobertura 2G en tu zona")
    print("   - Operador sin servicio 2G activo")
    print("   - Antena no conectada o defectuosa")
    print("   - Tarjeta SIM sin servicio de voz")
    print("=" * 50)
    return False

def make_call(phone_number):
    """Realiza una llamada al número especificado"""
    print(f"Realizando llamada a {phone_number}...")
    
    # Realiza la llamada
    command = f"ATD{phone_number};"
    response = send_at_command(command, 3000)
    
    if "OK" in response:
        print("Llamada iniciada correctamente")
        # Mantiene la llamada durante 30 segundos
        utime.sleep(30)
        # Cuelga la llamada
        hang_up()
        return True
    else:
        print("Error al iniciar llamada")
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
    print("=== Sistema de Botón de Pánico ===")
    print(f"Número de emergencia: {EMERGENCY_NUMBER}")
    print("Inicializando...")
    
    # Inicializa el módulo SIM800C
    if not init_sim800c():
        print("Error crítico: No se pudo inicializar el módulo")
        return
    
    print("\n¡Sistema listo!")
    print("Presiona el botón para realizar la llamada de emergencia")
    print("-" * 50)
    
    # Loop principal
    while True:
        if button_pressed():
            print("\n¡BOTÓN DE PÁNICO ACTIVADO!")
            print("=" * 50)
            
            # Realiza la llamada
            make_call(EMERGENCY_NUMBER)
            
            print("=" * 50)
            print("Sistema listo nuevamente\n")
        
        utime.sleep_ms(50)  # Pequeña pausa para no saturar el CPU

# Ejecuta el programa
if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nPrograma detenido por el usuario")
        hang_up()  # Asegura colgar cualquier llamada activa
    except Exception as e:
        print(f"Error: {e}")
        hang_up()