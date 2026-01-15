#!/usr/bin/env python3
"""
HP Omen Fan Control Script for Linux
Uses ectool to control laptop fan speeds via EC registers
Based on OmenMon register mappings

SAFETY: Only writes to LIVE registers - values reset on reboot
Author: Created for fan control on Linux systems
"""

import subprocess
import sys
import time

# EC Register addresses for fan control (from OmenMon EcData.cs)
class ECRegisters:
    # Fan Speed Control (Percentages 0-100%)
    XSS1 = 0x2C  # Left Fan Set Speed [%]
    XSS2 = 0x2D  # Right Fan Set Speed [%]
    
    # Fan Speed Reading (Percentages 0-100%)
    XGS1 = 0x2E  # Left Fan Get Speed [%] 
    XGS2 = 0x2F  # Right Fan Get Speed [%]
    
    # Manual Control Toggle
    OMCC = 0x62  # Manual Fan Control (0=auto, 1=manual)
    XFCD = 0x63  # Manual Fan Auto Countdown [s] (0=stay manual)
    
    # Temperature Sensors
    CPUT = 0x57  # CPU Temperature [°C]
    GPTM = 0xB7  # GPU Temperature [°C]
    
    # RPM Readings (16-bit values)
    RPM1 = 0xB0  # Left Fan RPM Low Byte
    RPM2 = 0xB1  # Left Fan RPM High Byte  
    RPM3 = 0xB2  # Right Fan RPM Low Byte
    RPM4 = 0xB3  # Right Fan RPM High Byte

def run_ectool_command(args):
    """
    Execute ectool command safely with error handling
    
    Args:
        args: List of command arguments for ectool
    
    Returns:
        Command output or None if failed
    """
    try:
        result = subprocess.run(
            ["ectool"] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10  # Prevent hanging
        )
        
        if result.returncode != 0:
            # Only show error if it's not just a help/version command
            if args not in [["--help"], ["-h"], ["--version"], ["-v"]]:
                print(f"❌ ectool error: {result.stderr.strip()}")
            return None
            
        return result.stdout.strip()
        
    except subprocess.TimeoutExpired:
        print("❌ ectool command timed out")
        return None
    except FileNotFoundError:
        print("❌ ectool not found. Please install ec-utils package")
        return None
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return None

def read_ec_register(register):
    """
    Read value from EC register using ectool dump and parsing
    
    Args:
        register: Register address (hex)
    
    Returns:
        Integer value or None if failed
    """
    # Get full EC dump since this ectool version doesn't have individual register read
    result = run_ectool_command(["-d"])
    if result is None:
        return None
    
    try:
        # Parse the dump to find our register
        lines = result.split('\n')
        for line in lines:
            line = line.strip()
            if not line or line.startswith("EC RAM:") or ':' not in line:
                continue
                
            addr_str, values_str = line.split(":", 1)
            base_addr = int(addr_str.strip(), 16)
            values = values_str.strip().split()
            
            # Check if our target register is in this line
            for i, value in enumerate(values):
                current_addr = base_addr + i
                if current_addr == register:
                    return int(value, 16)
                    
        print(f"❌ Register {hex(register)} not found in EC dump")
        return None
        
    except (ValueError, IndexError) as e:
        print(f"❌ Error parsing EC dump for register {hex(register)}: {e}")
        return None

def write_ec_register(register, value):
    """
    Write value to EC register using ectool -w and -z
    
    Args:
        register: Register address (hex)
        value: Value to write (0-255)
    
    Returns:
        True if successful, False otherwise
    """
    if not (0 <= value <= 255):
        print(f"❌ Invalid value {value}. Must be 0-255")
        return False
    
    # This ectool version uses -w for address and -z for data
    result = run_ectool_command(["-w", hex(register), "-z", hex(value)])
    if result is None:
        return False
        
    print(f"✅ Wrote {hex(value)} to register {hex(register)}")
    return True

def validate_fan_percentage(percentage):
    """
    Validate fan speed percentage input
    
    Args:
        percentage: Fan speed percentage
    
    Returns:
        True if valid, False otherwise
    """
    if not isinstance(percentage, int):
        return False
    return 0 <= percentage <= 100

def get_current_fan_info():
    """
    Read and display current fan speeds and temperatures
    """
    print("\n" + "="*50)
    print("📊 CURRENT SYSTEM STATUS")
    print("="*50)
    
    # Read temperatures
    cpu_temp = read_ec_register(ECRegisters.CPUT)
    gpu_temp = read_ec_register(ECRegisters.GPTM)
    
    print(f"🌡️  CPU Temperature: {cpu_temp}°C" if cpu_temp else "🌡️  CPU Temperature: Unable to read")
    print(f"🌡️  GPU Temperature: {gpu_temp}°C" if gpu_temp else "🌡️  GPU Temperature: Unable to read")
    
    # Read current fan speeds (percentages)
    left_fan_pct = read_ec_register(ECRegisters.XGS1)
    right_fan_pct = read_ec_register(ECRegisters.XGS2)
    
    print(f"🌪️  Left Fan Speed: {left_fan_pct}%" if left_fan_pct is not None else "🌪️  Left Fan Speed: Unable to read")
    print(f"🌪️  Right Fan Speed: {right_fan_pct}%" if right_fan_pct is not None else "🌪️  Right Fan Speed: Unable to read")
    
    # Read RPM values (combine high and low bytes)
    rpm1_low = read_ec_register(ECRegisters.RPM1)
    rpm1_high = read_ec_register(ECRegisters.RPM2)
    rpm2_low = read_ec_register(ECRegisters.RPM3)  
    rpm2_high = read_ec_register(ECRegisters.RPM4)
    
    if all(x is not None for x in [rpm1_low, rpm1_high]):
        left_rpm = (rpm1_high << 8) | rpm1_low
        print(f"⚡ Left Fan RPM: {left_rpm}")
    
    if all(x is not None for x in [rpm2_low, rpm2_high]):
        right_rpm = (rpm2_high << 8) | rpm2_low
        print(f"⚡ Right Fan RPM: {right_rpm}")
    
    # Check if manual control is active
    manual_control = read_ec_register(ECRegisters.OMCC)
    if manual_control is not None:
        status = "MANUAL" if manual_control == 1 else "AUTO"
        print(f"🎛️  Control Mode: {status}")

    fan_timeout = read_ec_register(ECRegisters.XFCD)
    if fan_timeout is not None:
        print(f"⏲️  Timer till Auto: {fan_timeout}")

def enable_manual_control():
    """
    Enable manual fan control mode
    
    Returns:
        True if successful, False otherwise
    """
    print("🔧 Enabling manual fan control...")
    
    # Enable manual control (write 1 to OMCC register)
    if not write_ec_register(ECRegisters.OMCC, 1):
        print("❌ Failed to enable manual control")
        return False
    
    # Set timeout to 0 (stay in manual mode until disabled)
    if not write_ec_register(ECRegisters.XFCD, 0):
        print("⚠️  Warning: Could not disable auto-timeout")
    
    print("✅ Manual fan control enabled")
    return True

def disable_manual_control():
    """
    Disable manual fan control (return to automatic)
    Also clears any manual speed settings
    
    Returns:
        True if successful, False otherwise  
    """
    print("🔧 Disabling manual fan control (returning to auto)...")
    
    # Step 1: Clear manual fan speed settings first
    print("🧹 Clearing manual speed settings...")
    
    # Clear left fan speed (set to 0)
    if not write_ec_register(ECRegisters.XSS1, 0):
        print("⚠️  Warning: Could not clear left fan speed")
    
    # Clear right fan speed (set to 0) 
    if not write_ec_register(ECRegisters.XSS2, 0):
        print("⚠️  Warning: Could not clear right fan speed")
    
    # Step 2: Disable manual control (write 0 to OMCC register)
    if not write_ec_register(ECRegisters.OMCC, 0):
        print("❌ Failed to disable manual control")
        return False
    
    # Step 3: Reset the countdown timer to default (optional)
    write_ec_register(ECRegisters.XFCD, 0)
    
    print("✅ Returned to automatic fan control")
    print("⏳ Fans should return to normal speeds in a few seconds...")
    
    # Wait a moment for the EC to process the changes
    time.sleep(2)
    
    return True

def set_fan_speeds(left_pct, right_pct):
    """
    Set both fan speeds to specified percentages
    
    Args:
        left_pct: Left fan speed percentage (0-100)
        right_pct: Right fan speed percentage (0-100)
    
    Returns:
        True if successful, False otherwise
    """
    # Validate input values
    if not validate_fan_percentage(left_pct):
        print(f"❌ Invalid left fan percentage: {left_pct}")
        return False
        
    if not validate_fan_percentage(right_pct):
        print(f"❌ Invalid right fan percentage: {right_pct}")
        return False
    
    print(f"🌪️  Setting fans: Left={left_pct}%, Right={right_pct}%")
    
    # Write to fan speed registers
    success = True
    
    if not write_ec_register(ECRegisters.XSS1, left_pct):
        print("❌ Failed to set left fan speed")
        success = False
    
    if not write_ec_register(ECRegisters.XSS2, right_pct):
        print("❌ Failed to set right fan speed")
        success = False
    
    if success:
        print("✅ Fan speeds set successfully")
        # Wait a moment for changes to take effect
        time.sleep(1)
        
    return success

def interactive_fan_control():
    """
    Interactive menu for fan control
    """
    while True:
        print("\n" + "="*50)
        print("🌪️  HP OMEN FAN CONTROL - LINUX")
        print("="*50)
        print("1. 📊 Show current status")
        print("2. 🎛️  Enable manual control")
        print("3. 🌪️  Set fan speeds")
        print("4. 💤 Set quiet mode (25%)")
        print("5. ⚡ Set performance mode (75%)")
        print("6. 🚀 Set maximum cooling (100%)")
        print("7. 🔄 Return to automatic control")
        print("8. 🚪 Exit")
        print("="*50)
        
        try:
            choice = input("Enter your choice (1-8): ").strip()
            
            if choice == "1":
                get_current_fan_info()
                
            elif choice == "2":
                enable_manual_control()
                
            elif choice == "3":
                print("\n🌪️  CUSTOM FAN SPEEDS")
                print("Enter percentages (0-100%):")
                
                try:
                    left = int(input("Left fan speed (%): "))
                    right = int(input("Right fan speed (%): "))
                    
                    if validate_fan_percentage(left) and validate_fan_percentage(right):
                        # Ensure manual control is enabled first
                        if enable_manual_control():
                            set_fan_speeds(left, right)
                    else:
                        print("❌ Invalid percentages. Must be 0-100%")
                        
                except ValueError:
                    print("❌ Please enter valid numbers")
            
            elif choice == "4":
                print("\n💤 QUIET MODE - Setting both fans to 25%")
                if enable_manual_control():
                    set_fan_speeds(25, 25)
                    
            elif choice == "5":
                print("\n⚡ PERFORMANCE MODE - Setting both fans to 75%")
                if enable_manual_control():
                    set_fan_speeds(75, 75)
                    
            elif choice == "6":
                print("\n🚀 MAXIMUM COOLING - Setting both fans to 100%")
                print("⚠️  This will be LOUD!")
                confirm = input("Continue? (y/N): ").lower()
                if confirm == 'y':
                    if enable_manual_control():
                        set_fan_speeds(100, 100)
                        
            elif choice == "7":
                disable_manual_control()
                
            elif choice == "8":
                print("\n👋 Exiting...")
                # Don't automatically return to auto control
                print("ℹ️  Fan settings preserved - use option 7 to return to auto if needed")
                break
                
            else:
                print("❌ Invalid choice. Please enter 1-8")
                
        except KeyboardInterrupt:
            print("\n\n⚠️  Interrupted!")
            print("ℹ️  Fan settings preserved - run script again and use option 7 to return to auto if needed")
            break
        except Exception as e:
            print(f"❌ Unexpected error: {e}")

def main():
    """
    Main function - entry point
    """
    print("🌪️  HP Omen Fan Control for Linux")
    print("⚠️  SAFETY: All changes reset on reboot")
    print("📋 Requires: ectool (ec-utils package)")
    
    # Check if ectool is available by trying to get version
    test_result = subprocess.run(["ectool", "--version"], capture_output=True, text=True)
    if test_result.returncode != 0:
        # Try alternative detection - run ectool with no args
        test_result = subprocess.run(["ectool"], capture_output=True, text=True)
        if test_result.returncode != 0 and "usage:" not in test_result.stdout.lower():
            print("\n❌ ectool not found or not working!")
            print("📦 Install with: sudo apt install ec-utils")
            print("🔑 Make sure to run with sudo permissions")
            sys.exit(1)
    
    print("✅ ectool found, starting fan control...\n")
    
    try:
        interactive_fan_control()
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted!")
        print("ℹ️  Fan settings preserved - restart to return to auto, or run script again with option 7")
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        print("🔄 Attempting to restore automatic control due to error...")
        disable_manual_control()
        sys.exit(1)

if __name__ == "__main__":
    main()