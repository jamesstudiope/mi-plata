#!/usr/bin/env bash
# Android solo acepta una actualización firmada con la misma llave que la versión
# anterior. La llave se crea la primera vez y se guarda en un borrador de Releases,
# que solo ve quien puede editar este repositorio. Ese borrador no se debe publicar.
set -euo pipefail

nombre="NO PUBLICAR - llave de firma del APK"
id=$(gh api "repos/$GH_REPO/releases?per_page=100" --paginate \
  --jq ".[] | select(.draft and .name == \"$nombre\") | .assets[] | select(.name == \"llave.p12\") | .id" | head -1)

clave="mi-finanzas" # No protege nada: lo que se cuida es el archivo.
if [ -n "$id" ]; then
  gh api "repos/$GH_REPO/releases/assets/$id" -H "Accept: application/octet-stream" > "$LLAVE_ARCHIVO"
else
  # Si ya hay versiones publicadas, una llave nueva impediría actualizarlas.
  if [ -n "$(gh api "repos/$GH_REPO/releases" --jq '.[] | select(.draft | not) | .id' | head -1)" ]; then
    echo "::error::No está el borrador '$nombre' con llave.p12. Lee android/LEEME.md."
    exit 1
  fi
  keytool -genkeypair -keystore "$LLAVE_ARCHIVO" -storetype PKCS12 -storepass "$clave" -keypass "$clave" \
    -alias mifinanzas -keyalg RSA -keysize 3072 -validity 18250 -dname "CN=Mi Finanzas"
  gh release create llave-de-firma "$LLAVE_ARCHIVO" --draft --latest=false --title "$nombre" \
    --notes "Con este archivo se firman las actualizaciones del APK. No lo publiques ni lo borres."
fi
echo "LLAVE_CLAVE=$clave" >> "$GITHUB_ENV"
