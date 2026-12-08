<?php

namespace App\Support;

/**
 * Validação local do JWT (RS256) emitido pelo serviço de usuários, só com a chave
 * pública. Pagamentos não chama mais /users/verify-token a cada requisição.
 */
class Jwt
{
    private static function b64(string $value): string|false
    {
        return base64_decode(strtr($value, '-_', '+/') . str_repeat('=', (4 - strlen($value) % 4) % 4), true);
    }

    /** @return array{user_id:int,role:string,email:string}|null */
    public static function verify(?string $token): ?array
    {
        $publicKey = env('JWT_PUBLIC_KEY');
        if (!$token || !$publicKey) {
            return null;
        }
        $parts = explode('.', $token);
        if (count($parts) !== 3) {
            return null;
        }
        [$h, $p, $s] = $parts;
        $header = json_decode((string) self::b64($h), true);
        $claims = json_decode((string) self::b64($p), true);
        $signature = self::b64($s);
        // Algoritmo fixo: rejeita "none" e troca para HS256
        if (!is_array($header) || ($header['alg'] ?? null) !== 'RS256' || !is_array($claims) || $signature === false) {
            return null;
        }
        if (openssl_verify("$h.$p", $signature, $publicKey, OPENSSL_ALGO_SHA256) !== 1) {
            return null;
        }
        if (($claims['iss'] ?? null) !== 'servico-usuario' || !isset($claims['exp']) || time() >= (int) $claims['exp']) {
            return null;
        }
        return $claims;
    }
}
