package com.sd.servico_agendamento.messaging;

import com.sd.servico_agendamento.dto.NotificacaoDTO;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
@Slf4j
public class NotificationProducer {

    private final RabbitTemplate rabbitTemplate;

    @Value("${notificacoes.exchange}")
    private String exchange;

    @Value("${notificacoes.routing-key}")
    private String routingKey;

    public void enviarNotificacao(String email, String assunto, String mensagem) {
        NotificacaoDTO notificacao = NotificacaoDTO.builder()
                .email(email)
                .assunto(assunto)
                .mensagem(mensagem)
                .build();

        try {
            log.info("Enviando notificação para RabbitMQ: {}", assunto);
            var correlation = new org.springframework.amqp.rabbit.connection.CorrelationData(java.util.UUID.randomUUID().toString());
            String requestId = com.sd.servico_agendamento.config.RequestId.current();
            rabbitTemplate.convertAndSend(exchange, routingKey, notificacao, message -> {
                // Correlation-id segue na mensagem AMQP até o serviço de notificações
                if (requestId != null) {
                    message.getMessageProperties().setHeader("x-request-id", requestId);
                    message.getMessageProperties().setCorrelationId(requestId);
                }
                return message;
            }, correlation);
            var confirm = correlation.getFuture().get(5, java.util.concurrent.TimeUnit.SECONDS);
            if (!confirm.isAck() || correlation.getReturned() != null) {
                throw new IllegalStateException("Broker não confirmou a entrega roteada");
            }
        } catch (Exception e) {
            log.error("Erro ao enviar notificação para RabbitMQ: {}", e.getMessage());
            throw new IllegalStateException("Notificação permanece pendente", e);
        }
    }
}
