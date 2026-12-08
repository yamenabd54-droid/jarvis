import psutil
for p in psutil.process_iter(['pid', 'name', 'cmdline']):
    try:
        if p.info['cmdline']:
            cmd = ' '.join(p.info['cmdline']).lower()
            if any(x in cmd for x in ['python', 'jarvis', 'honey', 'security']):
                print(p.info['pid'], p.info['name'], p.info['cmdline'])
    except:
        pass