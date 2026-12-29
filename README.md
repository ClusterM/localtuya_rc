# LocalTuyaIR Remote Control integration for Home Assistant

Many users rely on the [LocalTuya](https://github.com/rospogrigio/localtuya) integration for Home Assistant to control Tuya-based devices locally, without relying on cloud services. However, this popular integration currently does not support IR remote controller emulators. As a result, those wishing to integrate Tuya’s Wi-Fi-based IR remote emulators into their smart home environment are left without a straightforward solution.

![image](https://github.com/user-attachments/assets/a7f441d4-75b2-4a68-aadd-288f4f013149)

This integration addresses that gap. It provides full local control of Tuya Wi-Fi IR remote controllers within Home Assistant, entirely bypassing the Tuya cloud. By doing so, you gain:
* Local Control: No external cloud services required. All communication remains within your local network, improving reliability and responsiveness.
* Flexible IR Control: Seamlessly integrate Wi-Fi-based IR remote emulators from Tuya, enabling you to manage a wide range of IR-controlled devices—such as TVs, air conditioners, and audio systems—directly from Home Assistant.

**Attention! The author no longer actively develops this project, as they no longer use Tuya IR remote controller emulators. Therefore, further development of the project now depends entirely on the community. The author has flashed their Tuya device with ESPHome firmware, and it now works much faster, much more reliably, and no longer uses Tuya’s closed protocol. You are recommended to do the same.**

## Integration setup

### Installation
####  Installation via HACS (Recommended)
The Home Assistant Community Store (HACS) is a powerful tool that allows you to discover and manage custom integrations and plugins. If you haven't installed HACS yet, refer to the official installation guide: https://www.hacs.xyz/docs/use/download/download/.

Just click on the button:

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=clusterm&repository=localtuya_rc)

Or follow these steps:
* Navigate to HACS → Integrations in your Home Assistant sidebar.
* Click on the search icon and type "LocalTuyaIR Remote Control".
* Select the integration from the search results.
* Click Install.
* After installation, restart Home Assistant to load the new integration.
* Go to Settings → Devices & Services → Add Integration.
* Search for "LocalTuyaIR Remote Control" and follow the setup wizard.

#### Manual Installation
If you prefer manual installation or are not using HACS, follow these steps:
* Visit the [Releases](https://github.com/ClusterM/localtuya_rc/releases) page of the integration's GitHub repository.
* Download the latest .zip file.
* Unzip the downloaded file.
* Locate the "localtuya_rc" directory inside the extracted contents (in "custom_components" directory).
* Move the "localtuya_rc" folder to your Home Assistant's custom_components directory.
* After copying the files, restart Home Assistant to recognize the new integration.
* Navigate to Settings → Devices & Services → Add Integration.
* Search for LocalTuyaIR Remote Control and follow the setup wizard.

### Local Key

Just like other Tuya devices controlled locally, you’ll need to obtain the device’s “local key” (the encryption key) to manage the IR remote emulator without relying on the cloud. If you already know the local key, you can provide it manually. Otherwise, let the setup wizard guide you through retrieving it via the Tuya API. Unfortunately, this still requires creating a developer account at iot.tuya.com and linking it to your existing Tuya account. After linking, the integration uses your API credentials (Access ID and Access Secret) to automatically fetch the local key.

#### Providing the Local Key Manually

If you have already obtained the local key for your IR remote device through other means, simply select "Enter the local key manually" and follow the prompts to input the key during the integration setup.

#### Automated Retrieval via Tuya API

If you don’t have the local key at hand, the setup wizard can retrieve it for you — but you must supply the necessary Tuya API credentials. Here’s what you need to do:
* Add your Tuya IR remote emulator device to the Tuya Smart or Smart Life app ([for Android](https://play.google.com/store/apps/details?id=com.tuya.smartlife) or [for iOS](https://apps.apple.com/us/app/smart-life-smart-living/id1115101477)). Yes, you need to do it even if you want to control it locally.
* Create a Tuya IoT Developer Account at [iot.tuya.com](https://iot.tuya.com) and log in to access the Tuya IoT Platform dashboard.
* Click on `Cloud`

  ![image](https://user-images.githubusercontent.com/4236181/139099858-ad859219-ae39-411d-8b6f-7edd39684c90.png)

* Click on the `Create Cloud Project` button

  ![image](https://user-images.githubusercontent.com/4236181/139100737-7d8f5784-9e2f-492e-a867-b8f6765b3397.png)

* Enter any name for your project, select "Smart Home" for industry and development method. You can select any data center but you **must** remember which one you chose.

  ![image](https://user-images.githubusercontent.com/4236181/139101390-2fb4e88f-235c-4872-91a1-3e78ee6217f8.png)

* Authorize API Services

  ![image](https://github.com/user-attachments/assets/5ba180da-1d50-495e-8074-f03df03d7eb5)

  > Note: You need access to the "IoT Core" service, but only a one-month trial period is available after registration. If you need to obtain a local key again later, you will have to extend the trial on the "Service API" tab. Guide: https://community.home-assistant.io/t/tuya-dev-account-renewal-steps/685268

* Copy and save your **Client ID** and **Client Secret**.

  ![image](https://user-images.githubusercontent.com/4236181/139103527-0a048527-ddc2-40c3-aa99-29db0d3cb94c.png)

* Select `Devices`.

  ![image](https://user-images.githubusercontent.com/4236181/139103834-927c6c02-5860-40d6-829d-5a5dfc9091b6.png)

* Select `Link Tuya App Account`.

  ![image](https://user-images.githubusercontent.com/4236181/139103967-45cf78f0-375b-49db-a111-7c8509abc5c0.png)

* Click on `Add App Account` and it will display a QR code.

  ![image](https://user-images.githubusercontent.com/4236181/139104100-e9b25366-2feb-489b-9044-322ca1dad9c6.png)

* Scan the QR code using your mobile phone and Smart Life app by going to the "Me" tab and clicking on the QR code button [..] in the upper right hand corner of the app. Your account should appear on the list.

  ![image](https://user-images.githubusercontent.com/4236181/139104842-b93b5285-bf76-4eb2-b01b-8f6aa54fdcd9.png)

  You can check the 'Devices' tab to see if your device is listed.

* Now, you have your Tuya API credentials. Go to the Home Assistant integration setup and select "Obtain the local key using the Tuya Cloud API". Enter your **Client ID** and **Client Secret** and select the data center you chose earlier.

  ![image](https://github.com/user-attachments/assets/c28ac38f-2154-496c-8fd9-2c0b8f3b4ab1)

* If everything is correct, the integration will find your device on the local network and fill all the necessary information for you. Just click "Submit" and you're done!

### YAML Configuration
You can also configure the integration using classic YAML configuration. Here is an example:

```yaml
remote:
  - platform: localtuya_rc
    name: My Remote
    host: 10.13.1.34
    device_id: bf8c72d8a60c61a70fpje0
    local_key: your_local_key
    protocol_version: '3.3'
```

### If the device IP address changes

The integration connects to the IP address saved during setup and doesn't look for the device again by itself. If your router gives the device a new address, the remote becomes unavailable and the log shows `Network Error: Unable to Connect` (Err 901), while the Smart Life app may still work through the cloud. To avoid this, reserve a fixed IP address for the device in your router's DHCP settings.

To update the address, go to Settings → Devices & Services → LocalTuyaIR Remote Control, open the menu of the device entry and select "Reconfigure". You can scan the network or enter the new IP address manually. The scan relies on UDP broadcasts, so it may not find the device if it is on another subnet or VLAN, or if Home Assistant runs in Docker without host networking. In that case, find the address in your router and enter it manually. If you use YAML configuration, change `host` and restart Home Assistant.


## How to use

This integration creates a new "remote.*" entity for your IR remote controller. But "Remote" entities are not directly controllable. You must use the `remote.send_command` service to send IR commands to your device and `remote.learn_command` service to learn new commands (read button codes from your remote). So, you can create scripts, automations, or even use the `remote.send_command` service directly from the Developer Tools to control your IR devices.

### Learn new commands (how to get button codes)

To learn new commands, call the `remote.learn_command` service and pass the entity_id of your remote controller. You can do it from the Developer Tools. You must specify a `command` parameter with the name of the command you want to learn. 
You can make integration to remember the button code by passing a `device` parameter. If you don't pass it, the button code will be shown in the notification only.

In YAML, put the `command` and `device` names in quotes if YAML could read them as something other than text, e.g. `command: "off"`. Unquoted `off`, `on`, `yes` and `no` are booleans in YAML, so Home Assistant would learn and look up the command as `False` or `True` instead.

![image](https://github.com/user-attachments/assets/1c08c1d4-67a4-4737-9b35-f0624d64aafe)

After calling the service, you will receive a notification which asks you to press the button on your real remote controller. Point your remote controller at the IR receiver of your Wi-Fi IR remote emulator and press the button you want to learn. If the learning process is successful, you will receive a notification with the button code with some additional instructions.

![image](https://github.com/user-attachments/assets/6fdd7928-86cb-4f3c-9c95-8bab40e708d9)

This integration tries to decode the button code using different IR protocols. If it fails, you will receive a notification with the raw button code. See below for more information on how to format IR codes.

Please note that this Tuya device is a crappy one (at least my one) and it may require multiple attempts to learn a command. Sometimes it may not work at all until you restart the device. If you have any issues with learning commands, please try to restart the device and try again.

### Send commands

To send commands, call the `remote.send_command` service and pass the entity_id of your remote controller. You can use it in scripts and automations. Of course, you can try it from the Developer Tools as well. There are two methods to send commands: specifying a name of the previously learned command or passing a button code. To send a command by name, you must specify a `device` parameter with the name of the device you specified during learning:

```yaml
service: remote.send_command
data:
  entity_id: remote.my_remote
  command: Power
  device: TV
```

To send a command by button code, just pass the `command` parameter with the button code:

```yaml
service: remote.send_command
data:
  entity_id: remote.my_remote
  command: nec:addr=0xde,cmd=0xed
```


### Infrared adapter entity (for LG Infrared, Samsung Infrared, etc.)

On Home Assistant Core 2026.4 and later, this integration also registers an `infrared.*` entity for your Tuya IR hub, implementing Home Assistant's newer [Infrared](https://www.home-assistant.io/integrations/infrared/) building-block platform. This is separate from, and in addition to, the `remote.*` entity described above.

Brand-specific device integrations built on this newer architecture (e.g. "LG Infrared", "Samsung Infrared") ask you to pick "the emitter from your infrared remote adapter" during setup — they only recognize entities from this `infrared` platform, not arbitrary `remote.*` entities. With this integration's `infrared.*` entity, your Tuya IR hub becomes selectable there, so you can use those integrations' brand-specific codes instead of maintaining your own learned-code tables via `remote.learn_command`.

This entity has no services of its own — it's a plumbing entity that other integrations send commands through. Its "last command sent" timestamp updates automatically as those integrations use it, and its availability follows the `remote.*` entity above, since both share the same connection to the device.

On older Home Assistant Core versions (before 2026.4, which introduced this platform), only the `remote.*` entity is created; this is detected automatically and requires no configuration.

## IR Code Formatting

When defining IR commands for the Tuya IR remote emulator in Home Assistant, each code is represented as a single string. This string encodes the precise details of the IR command you want to send—either as a sequence of low-level raw timing values or by referencing a known IR protocol with corresponding parameters.

Because different devices and remotes may use various encoding schemes and timing, this flexible format ensures you can accurately represent a broad range of commands. Whether you’re dealing with a fully supported protocol like NEC or need to reproduce a custom signal captured from an unusual remote, these strings give you the necessary control and versatility.

Below are the three main formats you can use, along with details on how to specify parameters and numerical values.

### Raw Timing Format

The raw format allows you to directly specify the sequence of pulses and gaps as a list of timing values, measured in microseconds (or another timing unit depending on your configuration). This is useful when no known protocol fits your device, or if you have already captured the IR pattern and simply need to replay it.

```
raw:9000,4500,560,560,560,1690,560,1690,560
```

In this example, the comma-separated list of numbers represents the duration of each pulse or gap in the IR signal. The first number is the duration of the first pulse, the second number is the duration of the first gap, and so on. The values are in pairs, with the first number representing the pulse duration and the second number representing the gap duration.

### Protocol-Based Format

If your device uses a known IR protocol (like NEC, RC5, RC6, etc.), you can define the code using the protocol’s name followed by a series of key-value parameters. This approach is cleaner and more readable, and it leverages standard IR timing and data structures.

Example (NEC Protocol):
```
nec:addr=0x25,cmd=0x1E
```
Here, `addr` and `cmd` represent the address and command bytes defined by the NEC protocol. By using a recognized protocol, the integration takes care of the underlying timing details, making it easier to specify and understand the command.

For both raw and protocol-based formats, you can specify numeric values in either decimal or hexadecimal form. Hexadecimal values are prefixed with `0x`.

### Tuya Base64 Format
Tuya devices internally use a Base64 format for IR codes. You can get a Base64-encoded IR codes via the Tuya API. Usually integration will encode the IR code to Base64 automatically, but if you want to use it directly, you can specify the code in Base64 format, like this:
```
tuya:KCOUETACMAIwAjACMAIwAjACMAIwAjACMAIwAjACMAIwAjACMAKaBjACmgYwApoGMAKaBjACMAIwApoGMAKaBjACmgYwApoGMAIwAjACMAIwAjACMAIwAjACMAIwAjACMAIwAjACMAIwApoGMAKaBjACmgYwApoGMAKaBjACmgYwApoGMAI=
```

### Supported IR Protocols and Parameters

Below is a list of supported IR protocols with brief descriptions to help you choose the one suitable for your device.

#### NEC Protocols

- **nec**: The standard NEC protocol using a 32-bit code, widely used in consumer electronics. Requires parameters `addr` (address) and `cmd` (command).

- **nec-ext**: An extended version of the NEC protocol with a 32-bit code and a different structure for address and command. Also requires parameters `addr` and `cmd`.

- **nec42**: A 42-bit variant of the NEC protocol, providing a larger address range. Parameters: `addr` and `cmd`.

- **nec42-ext**: An extended version of the 42-bit NEC protocol for devices requiring additional address space. Requires `addr` and `cmd`.

#### RC Protocols

- **rc5**: The RC5 protocol is used in Philips devices and some other brands. Requires parameters `addr` and `cmd`, as well as an optional `toggle` parameter. RC5X is a variant of RC5 with a different toggle bit, it's supported and used for `cmd >= 64` (toggle bit is used as the 7th bit).

- **rc6**: An improved version of RC5, the RC6 protocol supports higher data transmission rates and more commands. Necessary parameters: `addr` and `cmd`. The `toggle` parameter is optional.

The `toggle` parameter can be 0 or 1 and is optional. It helps to distinguish between repeated commands. By default, the integration toggles the `toggle` parameter automatically.

#### Sony SIRC Protocols

Sony devices require the same SIRC frame to be repeated several times in a row (the receiver intentionally ignores single frames to filter out random IR flashes). The minimum specified by the protocol is 3 frames, but some devices need more (5–7 frames have been observed in the wild). All three SIRC variants therefore accept an optional `rep=N` parameter; when omitted, 3 frames are sent. When the integration *learns* a SIRC button it detects how many copies of the frame the original remote sent and stores `rep` accordingly, so a button captured from a device that needs 7 repeats is replayed with `rep=7` automatically.

- **sirc**: The standard Sony Infrared Remote Control (SIRC) protocol, usually using 12 bits. Requires `addr` and `cmd`. Optional: `rep` (1–16, default 3).

- **sirc15**: The 15-bit variant of the SIRC protocol, providing more commands. Parameters: `addr` and `cmd`. Optional: `rep` (1–16, default 3).

- **sirc20**: The 20-bit version of the SIRC protocol for devices with extended address and command space. Requires `addr` and `cmd`. Optional: `rep` (1–16, default 3).

#### Other Protocols

- **samsung32**: Used in Samsung devices, this 32-bit protocol requires `addr` and `cmd`.

- **kaseikyo**: A complex protocol used by Panasonic and other companies, requires parameters `vendor_id`, `genre1`, `genre2`, `data`, and `id`.

- **rca**: The RCA protocol used in RCA brand devices. Requires `addr` and `cmd`.

- **pioneer**: Used in Pioneer devices, this protocol requires `addr` and `cmd`.

- **ac**: Some air conditioners use this protocol (at least Gorenie and MDV). Usually 16-bit command contains 4-bit mode, 4-bit fan speed, 4-bit temperature and some other bits. Requires `addr` and `cmd`. `double` (repeat signal two times) and `closing` (add closing signal) parameters are optional.

- **gree**: Gree AC protocol, also used by Kelvinator and other Gree-made air conditioners. A message consists of one or more 8-byte blocks, passed as `b1`, `b2` and so on, in the order they are sent. Example: `gree:b1=0x09084050022000D0`. The checksum (the first hex digit of the last byte) is recalculated on sending, so you don't need to update it when you edit a code by hand.

- **midea**: Midea-family AC protocol (48-bit). Used by Midea-OEM rebranders such as Pioneer System, Comfee, Kaysun, Trotec, Lennox, EAS Electric, MDV, and many no-name Chinese splits. State frames use vendor marker `0xB2` and contain two payload bytes `a` (mode/fan/power) and `b` (temperature/mode), plus inverse copies of all three; some toggle/special button commands use vendor marker `0xB5` instead. The `auto-decode` step picks `midea` over `ac` whenever the vendor byte equals `0xB2` or `0xB5`.

  **Three parameter forms** are supported (mutually exclusive):

  - **Byte-level** (`a`, `b`, optional `pa`/`pb` preamble):
    - `midea:a=0x7B,b=0xE0` — fixed "Power off" magic value.
    - `midea:a=0xBF,b=0x70` — Cool 22°C, fan auto.
    - `midea:a=0xBF,b=0x70,pa=0xE0,pb=0x03` — same with the Sleep-mode preamble.

  - **Field-level** (human-readable; auto-derives `a`/`b` from the empirical Midea field map):
    - `midea:mode=cool,temp=22,fan=auto` — defaults: `power=on`. Modes: `cool`, `heat`, `auto`, `dry`, `fan`. Temps: 17–30°C. Fans: `auto`, `low`, `med`, `high`. In `auto` and `dry` modes the AC controls the fan and the user's `fan` value is ignored. In `fan` mode the user's `temp` is ignored.
    - `midea:power=off` — power off shortcut (returns the magic bytes).
    - `midea:mode=cool,temp=22,sleep=on` — same as above but with the standard sleep preamble (`pa=0xE0,pb=0x03`).

  - **Button-level** (toggle/special commands that don't carry mode/temp state):
    - `midea:button=swing` — toggle vertical swing.
    - `midea:button=turbo` — turbo cooling/heating for ~10 minutes, then returns to previous state.
    - `midea:button=led` — toggle the indoor unit's display panel and beep.

  Field semantics were derived empirically from EAS Electric EADVA25NT2 captures and matched against the IRremoteESP8266 4-bit Gray-coded temperature table. They should work for any Midea-OEM 48-bit-variant remote, but if your AC ignores the field-level command, capture the raw bytes via `remote.learn_command` and use the byte-level form. Button commands use a second vendor byte (`0xB5` instead of `0xB2`) for turbo and led; auto-decode reports them as `midea:button=...`.


## Credits

* This integration is based on the TinyTuya https://github.com/jasonacox/tinytuya by Jason Cox


## Donate

* [Become a sponsor on GitHub](https://github.com/sponsors/ClusterM)
* [Buy Me A Coffee](https://www.buymeacoffee.com/cluster)
* [Donation Alerts](https://www.donationalerts.com/r/clustermeerkat)
* [Boosty](https://boosty.to/cluster)
