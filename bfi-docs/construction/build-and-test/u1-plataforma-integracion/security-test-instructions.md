# Seguridad: U1

```sh
cd backend && python -m pip_audit -r requirements.txt --require-hashes --disable-pip   # sin vulnerabilidades conocidas
npm audit --omit=dev                                                                   # 0 vulnerabilidades
```

Cubierto por tests:

| Área | Qué se prueba |
|---|---|
| Autenticación | token inválido, vencido, revocado, fuera de gracia o de una integración inactiva → 401 único con `WWW-Authenticate`; el JWT de agente no sirve en el webhook |
| Autorización | scopes por vista y por tipo; solo supervisores gestionan; una integración ve solo sus pedidos (404) |
| Firma | ventana de ±300 s, firma incorrecta, firma repetida (nonce) y firma opcional igual verificada |
| SSRF | IP privadas, loopback, link-local, multicast, reservadas, IPv4-mapped en IPv6, CGNAT, redirecciones y `https` obligatorio fuera de local |
| Secretos | hash del token, `signing_secret` cifrado con Fernet, `redact` de `wst_…` y `sha256=…`; el token y el secreto se muestran una sola vez |
| Entrada | sobre tolerante, JSON Schema, 413 por tamaño y `Idempotency-Key` con regex |
