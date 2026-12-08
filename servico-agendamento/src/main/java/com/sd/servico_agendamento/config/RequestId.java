package com.sd.servico_agendamento.config;

import io.grpc.Context;
import io.grpc.Contexts;
import io.grpc.Metadata;
import io.grpc.ServerCall;
import io.grpc.ServerCallHandler;
import io.grpc.ServerInterceptor;
import org.slf4j.MDC;

import java.util.UUID;
import java.util.regex.Pattern;

/**
 * Correlation-id propagado entre serviços: chega pelo metadata gRPC "x-request-id",
 * vai para o MDC (aparece em todo log) e segue nas chamadas HTTP e mensagens AMQP.
 */
public final class RequestId {
    public static final String HEADER = "X-Request-ID";
    public static final String MDC_KEY = "requestId";
    public static final Metadata.Key<String> GRPC_KEY = Metadata.Key.of("x-request-id", Metadata.ASCII_STRING_MARSHALLER);
    public static final Context.Key<String> CONTEXT_KEY = Context.key("request-id");
    private static final Pattern SAFE = Pattern.compile("[A-Za-z0-9._-]{1,64}");

    private RequestId() {}

    public static String clean(String value) {
        return value != null && SAFE.matcher(value).matches() ? value : UUID.randomUUID().toString().replace("-", "").substring(0, 16);
    }

    /** Id da requisição atual (MDC), ou null fora de uma requisição. */
    public static String current() {
        return MDC.get(MDC_KEY);
    }

    public static void set(String value) {
        if (value == null) MDC.remove(MDC_KEY);
        else MDC.put(MDC_KEY, value);
    }

    /** Interceptor do servidor gRPC: lê o id do metadata e o coloca no Context da chamada. */
    public static class ServerInterceptorImpl implements ServerInterceptor {
        @Override
        public <Q, R> ServerCall.Listener<Q> interceptCall(ServerCall<Q, R> call, Metadata headers, ServerCallHandler<Q, R> next) {
            String id = clean(headers.get(GRPC_KEY));
            return Contexts.interceptCall(Context.current().withValue(CONTEXT_KEY, id), call, headers, next);
        }
    }
}
