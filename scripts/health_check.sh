#!/bin/bash
echo "=== HEALTH CHECK HKRELHR ==="

echo -n "Backend: "
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/health

echo -n " - PostgreSQL: "
sudo -u postgres pg_isready -q && echo "OK" || echo "FAIL"

echo -n "Redis: "
redis-cli ping | grep -q PONG && echo "OK" || echo "FAIL"

echo -n "Nginx: "
systemctl is-active nginx && echo "OK" || echo "FAIL"
