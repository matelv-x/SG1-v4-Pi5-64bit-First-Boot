"""Verified runtime-only payload for a stopped SG1 base installation."""
from pathlib import Path
import json,hashlib,os,sys,shutil,tempfile
ROOT=Path(__file__).resolve().parent.parent
PROFILES={
 'original':('original','ElectronicsOriginal',1,[96,97,98]),
 'servo_motorhat':('pca9685_servo','ElectronicsPCA9685Servo',3,[64,96]),
 'servo_tmc2209':('pca9685_servo_tmc2209','ElectronicsPCA9685ServoTMC2209',4,[64])}
def dispatcher(text,profile):
    module,cls,mode,devices=PROFILES[profile]
    bus=text[text.index('    def import_smbus'):text.index('    def get_hardware_mode(')]
    return f'''# Generated First Boot RC3. Driver fixed at installation.
HARDWARE_MODE_NONE = 0
HARDWARE_MODE_ORIGINAL = 1
class Electronics:
    def __new__(cls,app):
        if HardwareDetector(app).get_hardware_mode():
            from electronics_{module} import {cls}
            return {cls}(app)
        from electronics_none import ElectronicsNone
        return ElectronicsNone()

class HardwareDetector:
    def __init__(self, app):
        self.cfg=app.cfg
        self.log=app.log
        self.hardware_mode=None
        self.smbus=False
        self.import_smbus()

{bus}
    def get_hardware_mode(self):
        if self.hardware_mode is None:
            found=set(self.get_i2c_devices()) & {{'0x40','0x60','0x61','0x62'}}
            self.hardware_mode={mode} if found==set({list(map(hex,devices))!r}) else 0
        return self.hardware_mode
    def get_hardware_mode_name(self):
        return {profile!r} if self.get_hardware_mode() else 'simulation'
'''
def stage(dest,profile):
    module=PROFILES[profile][0]
    files=json.loads((ROOT/'install/runtime.json').read_text())
    if dest.exists():raise ValueError('Destination exists')
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        r=Path(temp)/'runtime';r.mkdir()
        for name,sha in files.items():
            path=Path(name)
            if path.is_absolute() or '..' in path.parts:raise ValueError(name)
            if path.name.startswith('electronics_') and path.name not in ('electronics_none.py','electronics_'+module+'.py'):continue
            if path.parts[0]=='scripts' and path.name not in ('speaker_on.py','tmc2209_disable.py' if profile=='servo_tmc2209' else 'motorhat_all_off.py'):continue
            src=ROOT/name
            if src.resolve()!=src or hashlib.sha256(src.read_bytes()).hexdigest()!=sha:raise ValueError('Invalid file '+name)
            target=r/name;target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src,target)
            if path.name=='electronics.py':target.write_text(dispatcher(src.read_text(),profile))
            if path.name=='stargate_config.py':
                s=src.read_text()
                i=s.index('        hardware_keys =');j=s.index('    def set_bulk',i)
                s=s[:i]+'''        internal = {"hardware_profile", "hardware_profile_name", "hardware_config_fields",
                    "stepper_driver", "stepper_use_motor_hat"}
        return {k:v for k,v in self.config.items() if k not in internal and not v.get("hidden")}

'''+s[j:]
                i=s.index('        if "stepper_use_motor_hat" in data:');j=s.index('        data_out =',i)
                target.write_text(s[:i]+'''        if set(data) & {"hardware_profile", "hardware_profile_name", "hardware_config_fields",
                        "stepper_driver", "stepper_use_motor_hat"}:
            raise ValueError("Change the hardware profile in First Boot.")
'''+s[j:])
            if path.suffix=='.py':compile(target.read_bytes(),name,'exec')
        (r/'logs').mkdir(exist_ok=True)
        r.rename(dest)
if __name__=='__main__':stage(Path(sys.argv[1]),sys.argv[2])
