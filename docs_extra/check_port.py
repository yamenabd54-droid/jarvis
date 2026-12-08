import socket
try:
    s = socket.socket()
    s.bind(('', 8080))
    print('Port 8080 free')
    s.close()
except OSError:
    print('Port 8080 in use')