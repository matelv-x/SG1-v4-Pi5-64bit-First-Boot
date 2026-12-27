import sys,json
from pathlib import Path
def check(root,profile):
    driver={'original':'original','servo_motorhat':'pca9685_servo','servo_tmc2209':'pca9685_servo_tmc2209'}[profile]
    active=profile=='servo_tmc2209'
    board=root/'classes/StargateMilkyWay'
    if {p.name for p in board.glob('electronics_*.py')}!={'electronics_none.py','electronics_'+driver+'.py'}:raise ValueError('Mixed electronics')
    for path in ('web/index.htm','main.py','classes/web_server.py','scripts/'+('tmc2209_disable.py' if active else 'motorhat_all_off.py')):
        if not (root/path).is_file():raise ValueError(path)
    for path in ('config/defaults-milkyway/config.json.dist','config/milkyway-config.json'):
        d=json.loads((root/path).read_bytes())
        if d['hardware_profile']['value']!=profile or d['stepper_driver']['value']!=('tmc2209' if active else 'motorkit') or d['stepper_use_motor_hat']['value'] is not (not active):raise ValueError('Profile mismatch')
        if 'hardware_config_fields' in d or sum(k.startswith('tmc2209_') for k in d)!=(6 if active else 0):raise ValueError('Wrong configuration')
    for p in root.rglob('*'):
        if any(k in p.name.lower() for k in ('stellar-archive','spoken_messages','retro_silence','matelv_addon','alarm_clock','extended_incoming')):raise ValueError(str(p))
        if not active and ('tmc2209' in p.name.lower() or (p.suffix in ('.py','.json','.dist','.sh') and b'tmc2209' in p.read_bytes().lower())):raise ValueError(str(p))
if __name__=='__main__':check(Path(sys.argv[1]),sys.argv[2])
