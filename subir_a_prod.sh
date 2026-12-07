#!/bin/bash
set -e
set -o pipefail

SERVER_IP="187.77.43.144"

# Capturador de errores local: si cualquier paso falla, se frena y muestra el cartel de error (NUNCA el de éxito)
error_handler() {
  local exit_code=$?
  local line_no=$1
  echo ""
  echo "=================================================="
  echo "❌ ERROR CRÍTICO: EL DESPLIEGUE NO PUDO COMPLETARSE"
  echo "Fallo en la línea: $line_no (Código de salida: $exit_code)"
  echo "Revisá los logs arriba para ver el error exacto."
  echo "=================================================="
  exit $exit_code
}
trap 'error_handler $LINENO' ERR

echo "======================================"
echo "🚀 INICIANDO DESPLIEGUE A PRODUCCIÓN"
echo "======================================"

echo "📦 1. Empaquetando código optimizado..."
python zip_prod.py

echo "☁️ 2. Subiendo al VPS..."
scp ViolettPilates-Deploy.zip root@$SERVER_IP:/root/

echo "🔄 3. Desplegando en servidor..."
ssh root@$SERVER_IP << 'ENDSSH'
  set -e
  set -o pipefail

  # Capturador de errores remoto: si falla cualquier compilación o migración en el VPS
  remote_error_handler() {
    local exit_code=$?
    echo ""
    echo "=================================================="
    echo "❌ ERROR EN EL VPS: Falló una tarea en el servidor"
    echo "=================================================="
    exit $exit_code
  }
  trap 'remote_error_handler' ERR

  echo "--- Limpiando código fuente viejo para evitar archivos huérfanos..."
  rm -rf /root/ViolettPilates/*

  echo "--- Descomprimiendo código fuente nuevo..."
  unzip -q -o /root/ViolettPilates-Deploy.zip -d /root/ViolettPilates
  cd /root/ViolettPilates

  echo "--- Construyendo frontend Pilates (separado, sin caché)..."
  docker compose build --no-cache frontend_pilates

  echo "--- Construyendo frontend Estética (separado, sin caché)..."
  docker compose build --no-cache frontend_estetica

  echo "--- Construyendo backend y proxy..."
  docker compose build --no-cache backend_pilates backend_estetica nginx_proxy

  echo "--- Iniciando todos los servicios..."
  docker compose up -d

  echo "--- Esperando que los backends arranquen (10s)..."
  sleep 10

  echo "--- Aplicando migraciones Pilates..."
  docker compose exec -T backend_pilates python manage.py migrate --noinput

  echo "--- Aplicando migraciones Estética..."
  docker compose exec -T backend_estetica python manage.py migrate --noinput

  echo "--- Recreando proxy Nginx (monta el nuevo nginx.conf y refresca IPs) y reiniciando backends..."
  docker compose restart backend_pilates backend_estetica
  docker compose up -d --force-recreate nginx_proxy
  sleep 4

  # Reconectar nginx_proxy a la red de FS Web si existe (para mantener fireseed.tech y alex.fireseed.tech activos)
  NGINX_CID=$(docker compose ps -q nginx_proxy)
  if [ -n "$NGINX_CID" ] && docker network ls --format '{{.Name}}' | grep -qx "fsweb_default"; then
    docker network connect fsweb_default "$NGINX_CID" 2>/dev/null || true
  fi

  echo "--- Verificando estado activo de los contenedores..."
  for svc in backend_pilates frontend_pilates backend_estetica frontend_estetica nginx_proxy; do
    if ! docker compose ps "$svc" | grep -q "Up"; then
      echo "❌ Error: El contenedor $svc no quedó en estado 'Up'."
      exit 1
    fi
  done

  echo "--- Ejecutando Smoke Tests reales de rutas y aislamiento de marcas..."
  docker compose exec -T nginx_proxy nginx -t
  sleep 3
  if ! curl -fsS -H "Host: violett.com.ar" -H "X-Forwarded-Proto: https" http://127.0.0.1/pilates/client-config.json | grep -q '"violett_pilates"'; then
    echo "❌ Error: /pilates/ NO está sirviendo la app de Pilates (posible cruce de IP o build)."
    exit 1
  fi
  if ! curl -fsS -H "Host: violett.com.ar" -H "X-Forwarded-Proto: https" http://127.0.0.1/estetica/app/client-config.json | grep -q '"violett_estetica"'; then
    echo "❌ Error: /estetica/app/ NO está sirviendo la app de Estética."
    exit 1
  fi
  if ! curl -fsS -H "Host: violett.com.ar" -H "X-Forwarded-Proto: https" http://127.0.0.1/pilates/api/planes/ >/dev/null; then
    echo "❌ Error: La API de Pilates (/pilates/api/planes/) no respondió HTTP 200."
    exit 1
  fi

  echo "--- ¡Servicios, contenedores y Smoke Tests verificados correctamente!"
ENDSSH

echo ""
echo "======================================"
echo "✅ ¡DESPLIEGUE COMPLETADO CON ÉXITO!"
echo "Todos los servicios están en línea."
echo "======================================"
