<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;

/** Correlation-id: aceita o X-Request-ID recebido (ou gera um) e o coloca em logs e resposta. */
class RequestId
{
    public static function clean(?string $value): string
    {
        return ($value && preg_match('/^[A-Za-z0-9._-]{1,64}$/', $value)) ? $value : substr(bin2hex(random_bytes(8)), 0, 16);
    }

    public function handle(Request $request, Closure $next)
    {
        $id = self::clean($request->header('X-Request-ID'));
        app()->instance('request_id', $id);
        Log::shareContext(['rid' => $id]);
        $response = $next($request);
        $response->headers->set('X-Request-ID', $id);
        if ($request->path() !== 'up') {
            Log::info("{$request->method()} /{$request->path()} -> {$response->getStatusCode()}");
        }
        return $response;
    }
}
