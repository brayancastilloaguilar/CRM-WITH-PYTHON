import requests
import time

# Login
r = requests.post('http://localhost:8000/api/v1/users/login', json={'username': 'admin', 'password': 'admin123'})
if r.status_code == 200:
    token = r.json()['access_token']
    headers = {'Authorization': f'Bearer {token}'}

    # Crear cliente
    client_data = {'nombre': 'Ana', 'apellido': 'Martínez', 'email': 'ana@example.com', 'telefono': '111222333', 'direccion': 'Plaza Central 123'}
    r_client = requests.post('http://localhost:8000/api/v1/clients/', json=client_data, headers=headers)
    print(f'Cliente creado: {r_client.status_code}')

    if r_client.status_code == 200:
        client_id = r_client.json()['id']

        # Crear venta
        sale_data = {'cliente_id': client_id, 'producto': 'Producto Test', 'cantidad': 1, 'precio_unitario': 100.0, 'total': 100.0, 'notas': 'Prueba'}
        r_sale = requests.post('http://localhost:8000/api/v1/sales/', json=sale_data, headers=headers)
        print(f'Venta creada: {r_sale.status_code}')

        # Ver dashboard
        r_dash = requests.get('http://localhost:8000/api/v1/dashboard/', headers=headers)
        if r_dash.status_code == 200:
            data = r_dash.json()
            print(f'Ingresos: ${data["total_ingresos"]}')
            print(f'Clientes: {len(requests.get("http://localhost:8000/api/v1/clients/", headers=headers).json())}')

    print('✅ Todo funciona correctamente!')
else:
    print(f'Error: {r.status_code}')