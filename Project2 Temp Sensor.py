import digitalio
import time
import board
if board.board_id in ("wiznet_w55rp20_evb_pico", "wiznet_w6300_evb_pico2"):
    import wiznet

import busio
import adafruit_dht

from adafruit_wiznet5k.adafruit_wiznet5k import *
import adafruit_wiznet5k.adafruit_wiznet5k_socketpool as socketpool

from adafruit_io.adafruit_io import IO_MQTT
import adafruit_minimqtt.adafruit_minimqtt as MQTT

try:
    from secrets import secrets
except ImportError:
    print("MQTT secrets are kept in secrets.py, please add them there!")
    raise



aio_username = secrets["aio_username"]
aio_key = secrets["aio_key"]

MY_MAC = "00:01:02:03:04:05"
IP_ADDRESS = (192, 168, 1, 100)
SUBNET_MASK = (255, 255, 255, 0)
GATEWAY_ADDRESS = (192, 168, 1, 1)
DNS_SERVER = (8, 8, 8, 8)

led = digitalio.DigitalInOut(board.LED)
led.direction = digitalio.Direction.OUTPUT

ethernetRst = digitalio.DigitalInOut(board.W5K_RST)
ethernetRst.direction = digitalio.Direction.OUTPUT

 
cs = digitalio.DigitalInOut(board.W5K_CS)


if board.board_id == "wiznet_w55rp20_evb_pico":
    spi_bus = wiznet.PIO_SPI(board.W5K_SCK, MOSI=board.W5K_MOSI, MISO=board.W5K_MISO)
elif board.board_id == "wiznet_w6300_evb_pico2":
    spi_bus = wiznet.PIO_SPI(board.W5K_SCK, quad_io0=board.W5K_MOSI, quad_io1=board.W5K_MISO, quad_io2=board.W5K_IO2, quad_io3=board.W5K_IO3)
else:
    spi_bus = busio.SPI(board.W5K_SCK, MOSI=board.W5K_MOSI, MISO=board.W5K_MISO)

# Reset W5x00 first
print("reset")
ethernetRst.value = False
time.sleep(1)
ethernetRst.value = True

eth = WIZNET5K(spi_bus, cs, is_dhcp=True, mac=MY_MAC, debug=False)

print("Chip Version:", eth.chip)
print("MAC Address:", [hex(i) for i in eth.mac_address])
print("My IP address is:", eth.pretty_ip(eth.ip_address))


def connected(clinet):
    print("Connected to Adafruit IO!")
    io.subscribe(group_key=group_name)

def disconnected(clinet):
    # This method is called when the mqtt_client disconnects
    # from the broker.
    print("Disconnected from Adafruit IO!")

def subscribe(client, userdata, topic, granted_qos):
    # This method is called when the client subscribes to a new feed.
    print("Subscribed to {0} with QOS level {1}".format(topic, granted_qos))
    
def message(client, topic, message):
    # Method callled when a client's subscribed feed has a new value.
    print("New message on topic {0}: {1}".format(topic, message))

def on_led_msg(client, topic, message):
    # Method callled when a client's subscribed feed has a new value.
    print("New message on topic {0}: {1}".format(topic, message))
    if message == "1":
        led.value = True
    elif message == "0":
        led.value = False
    else:
        print("Unexpected message on LED feed")

pool = socketpool.SocketPool(eth)

# Initialize a new MQTT Client object
mqtt_client = MQTT.MQTT(
    broker="io.adafruit.com",
    username=secrets["aio_username"],
    password=secrets["aio_key"],
    socket_pool=pool,
    is_ssl=False,
)

# Initialize an Adafruit IO MQTT Client
io = IO_MQTT(mqtt_client)

# Setup the callback methods above
io.on_connect = connected
io.on_disconnect = disconnected
io.on_message = message
io.on_subscribe = subscribe



def connected(client, userdata, flags, rc):
    print("Connected to MQTT broker!")


def disconnected(client, userdata, rc):
    print("Disconnected from MQTT broker!")

def message(client, topic, message):
    print(f"Received message on {topic}: {message}")

def publish(client, userdata, topic, pid):
    print(f"Published to {topic} with PID {pid}")
    if userdata is not None:
        print("Published User data:", userdata)

# set up the feed
temp_feed = secrets["aio_username"] + "/feeds/Temperature"
humi_feed = secrets["aio_username"] + "/feeds/Humidity"
form_feed = secrets["aio_username"] + "/feeds/Formaldehyde"


# Assign MQTT callback functions
mqtt_client.on_connect = connected
mqtt_client.on_disconnect = disconnected
mqtt_client.on_message = message
mqtt_client.on_publish = publish

# Connect to the MQTT broker
print("Connecting to MQTT broker...")
mqtt_client.connect()

#SFA30 device using UART
SFA30 = busio.UART(board.GP0, board.GP1,baudrate = 115200, bits = 8, parity = None, stop = 1)

# Reset I2C device and wait 10s before starting it.
SFA_reset = bytearray([0x7E ,0x00 ,0xD3 ,0x00 ,0x2C ,0x7E ])
SFA30.write(SFA_reset)
print("Preparing SFA30")
time.sleep(10)
print(SFA30.readline())
SFA_config = bytearray([0x7E ,0x00 ,0x00 ,0x01 ,0x00 ,0xFE ,0x7E ])
SFA30.write(SFA_config)
time.sleep(0.2)
SFA30.readline()

# Function to process raw data and extract readings
def set_reading_values(recv_data):
    # Check if the response starts and ends with the expected bytes
    if len(recv_data) < 9 or recv_data[0] != 0x7E or recv_data[-1] != 0x7E:
        print("Invalid response frame. Length:", len(recv_data), "Data:", recv_data)
        return None, None, None
    print(recv_data)
    # Extract values based on provided format
    formaldehyde_raw = (recv_data[3] << 8) | recv_data[4]
    humidity_raw = (recv_data[5] << 8) | recv_data[6]
    temperature_raw = (recv_data[7] << 8) | recv_data[8]
    
 
    # Convert to physical values using scale factors
    formaldehyde = formaldehyde_raw / 5.0  # Scale by 5 ppb
    humidity = humidity_raw / 100.0        # Scale by 100 %RH
    temperature = temperature_raw / 200.0   # Scale by 200 °C

    return formaldehyde, humidity, temperature

# Function to read data from SFA30 sensor
def get_sensor_readings():
    # Command to request readings
    SFA_get_data = bytearray([0x7E, 0x00, 0x03, 0x01, 0x02, 0xF9, 0x7E])
    SFA30.write(SFA_get_data)  # Send request command
    time.sleep(0.1)  # Wait for the sensor to respond

    recv_data = bytearray()  # Initialize a bytearray to store incoming data
    segmented_frame = SFA30.readline()  # Read the response

    while segmented_frame:
        recv_data.extend(segmented_frame)  # Append response to recv_data
        segmented_frame = SFA30.readline()  # Read next segment

    return set_reading_values(recv_data)  # Process and return the readings

# Set up digital output for the fan control
fan_control = digitalio.DigitalInOut(board.GP2)  # Adjust pin as necessary
fan_control.direction = digitalio.Direction.OUTPUT

# Function to control the fan based on temperature
def control_fan(temperature):
    if temperature > 25:
        fan_control.value = True  # Turn on the fan
        print("Fan ON")
    else:
        fan_control.value = False  # Turn off the fan
        print("Fan OFF")


temperature_offset = -5.0
# Example usage
while True:
    mqtt_client.loop()  # Handle MQTT tasks
    
    readings = get_sensor_readings()  # Get the readings from the sensor
    if None not in readings:
        
        temperature = readings[2] + temperature_offset
        
        control_fan(temperature)
        
        print("HCHO Concentration:", readings[0], "ppb")
        print("Humidity:", readings[1], "%")
        print("Temperature:", temperature, "°C")
        mqtt_client.publish(form_feed, readings[0])
        mqtt_client.publish(humi_feed, readings[1])
        mqtt_client.publish(temp_feed, temperature)
    else:
        print("Failed to retrieve valid readings.")
    time.sleep(3)  # Wait before the next reading
