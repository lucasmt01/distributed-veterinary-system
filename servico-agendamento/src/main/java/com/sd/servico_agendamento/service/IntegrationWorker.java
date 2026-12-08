package com.sd.servico_agendamento.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.sd.servico_agendamento.client.PagamentoClient;
import com.sd.servico_agendamento.config.RequestId;
import com.sd.servico_agendamento.dto.PagamentoRequestDTO;
import com.sd.servico_agendamento.messaging.NotificationProducer;
import com.sd.servico_agendamento.model.Consulta;
import com.sd.servico_agendamento.model.IntegrationTask;
import com.sd.servico_agendamento.repository.ConsultaRepository;
import com.sd.servico_agendamento.repository.IntegrationTaskRepository;
import lombok.extern.slf4j.Slf4j;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.client.HttpClientErrorException;

import java.net.InetAddress;
import java.time.format.DateTimeFormatter;
import java.util.Comparator;
import java.util.List;
import java.util.UUID;

/**
 * Processa o outbox (integration_tasks): pede/cancela pagamento e envia notificação.
 *
 * - Várias réplicas: cada uma reserva tarefas com SELECT ... FOR UPDATE SKIP LOCKED
 *   e um lease (locked_until). Se a réplica morrer, o lease expira e outra assume.
 * - Ordem: só entre tarefas da MESMA consulta (cancelamento nunca passa na frente da
 *   criação). Uma tarefa com problema não trava as das outras consultas.
 * - Falhas: erro transitório → nova tentativa com backoff exponencial (máx. MAX_ATTEMPTS);
 *   erro permanente (4xx, consulta inexistente) → status FAILED na hora.
 */
@Component
@Slf4j
public class IntegrationWorker {
    static final int MAX_ATTEMPTS = 10;
    private static final int BATCH = 10;
    private static final int LEASE_SECONDS = 60;
    private static final DateTimeFormatter DATA = DateTimeFormatter.ofPattern("dd/MM/yyyy 'às' HH:mm");

    private final IntegrationTaskRepository tasks;
    private final ConsultaRepository consultas;
    private final PagamentoClient pagamentos;
    private final NotificationProducer notifications;
    private final JdbcTemplate db;
    private final TransactionTemplate tx;
    private final String workerId;

    public IntegrationWorker(IntegrationTaskRepository tasks, ConsultaRepository consultas, PagamentoClient pagamentos,
                             NotificationProducer notifications, JdbcTemplate db, TransactionTemplate tx) {
        this.tasks = tasks;
        this.consultas = consultas;
        this.pagamentos = pagamentos;
        this.notifications = notifications;
        this.db = db;
        this.tx = tx;
        String host;
        try { host = InetAddress.getLocalHost().getHostName(); } catch (Exception e) { host = "agendamento"; }
        this.workerId = host + "-" + UUID.randomUUID().toString().substring(0, 6);
    }

    /** Erro que não adianta repetir (dados inválidos, recurso inexistente). */
    static class PermanentFailure extends RuntimeException {
        PermanentFailure(String message) { super(message); }
    }

    @Scheduled(fixedDelay = 1000, initialDelay = 5000)
    public void process() {
        List<Long> claimed;
        try {
            claimed = claim();
        } catch (Exception e) {
            log.warn("Não foi possível reservar tarefas: {}", e.getClass().getSimpleName());
            return;
        }
        if (claimed.isEmpty()) return;
        tasks.findAllById(claimed).stream().sorted(Comparator.comparing(IntegrationTask::getId)).forEach(this::run);
    }

    /** Reserva tarefas prontas para esta réplica numa transação curta. */
    List<Long> claim() {
        return tx.execute(status -> {
            List<Long> ids = db.queryForList("""
                    SELECT t.id FROM integration_tasks t
                    WHERE t.status IN ('PENDING','PROCESSING')
                      AND (t.next_attempt_at IS NULL OR t.next_attempt_at <= NOW(6))
                      AND (t.locked_until IS NULL OR t.locked_until < NOW(6))
                      AND NOT EXISTS (SELECT 1 FROM integration_tasks p
                                      WHERE p.consulta_id = t.consulta_id AND p.id < t.id
                                        AND p.status IN ('PENDING','PROCESSING'))
                    ORDER BY t.id LIMIT ?
                    FOR UPDATE SKIP LOCKED""", Long.class, BATCH);
            for (Long id : ids) {
                db.update("UPDATE integration_tasks SET status='PROCESSING', locked_by=?, " +
                          "locked_until=DATE_ADD(NOW(6), INTERVAL " + LEASE_SECONDS + " SECOND) WHERE id=?", workerId, id);
            }
            return ids;
        });
    }

    private void run(IntegrationTask task) {
        RequestId.set(task.getRequestId() != null ? task.getRequestId() : "task-" + task.getId());
        try {
            execute(task);
            db.update("UPDATE integration_tasks SET status='DONE', locked_until=NULL, last_error=NULL, attempts=attempts+1 WHERE id=?",
                    task.getId());
            log.info("Tarefa #{} {} da consulta #{} concluída por {}", task.getId(), task.getAction(), task.getConsultaId(), workerId);
        } catch (PermanentFailure e) {
            fail(task, e.getMessage());
        } catch (HttpClientErrorException e) {
            if (e.getStatusCode().value() == 408 || e.getStatusCode().value() == 429) retry(task, e);
            else fail(task, "HTTP " + e.getStatusCode().value() + " " + e.getResponseBodyAsString());
        } catch (Exception e) {
            retry(task, e);
        } finally {
            RequestId.set(null);
        }
    }

    private void execute(IntegrationTask task) {
        Consulta c = consultas.findById(task.getConsultaId())
                .orElseThrow(() -> new PermanentFailure("Consulta inexistente"));
        switch (task.getAction()) {
            case "CRIADA" -> {
                JsonNode payment = pagamentos.solicitarPagamento(PagamentoRequestDTO.builder()
                        .agendamentoId(c.getId())
                        .total(AgendamentoService.PRECOS.get(c.getServico()))
                        .paymentMethod("pix_simulado")
                        .customerEmail(c.getTutorEmail())
                        .tutorId(c.getTutorId())
                        .tutorNome(c.getTutorNome())
                        .animalNome(c.getAnimalNome())
                        .veterinarioNome(c.getVeterinarioNome())
                        .servico(c.getServico())
                        .dataHora(c.getHorario().getDataHora().toString())
                        .build());
                // Não sobrescreve um status mais novo (ex.: "paid" já confirmado pela saga).
                db.update("UPDATE consultas SET pagamento_id=?, pagamento_status=COALESCE(pagamento_status, ?) WHERE id=?",
                        payment.path("id").asLong(), payment.path("status").asText("pending"), c.getId());
            }
            case "CANCELADA" -> {
                try {
                    JsonNode payment = pagamentos.cancelar(c.getId());
                    db.update("UPDATE consultas SET pagamento_status=? WHERE id=?", payment.path("status").asText(), c.getId());
                } catch (HttpClientErrorException.NotFound e) {
                    log.info("Consulta #{} não tinha pagamento a cancelar", c.getId());
                }
            }
            case "CONFIRMADA" -> { /* só notifica */ }
            default -> throw new PermanentFailure("Ação desconhecida: " + task.getAction());
        }
        notify(task, c);
    }

    private void notify(IntegrationTask task, Consulta c) {
        String situacao = switch (task.getAction()) {
            case "CRIADA" -> "criada, aguardando pagamento";
            case "CONFIRMADA" -> "confirmada";
            case "CANCELADA" -> "cancelada";
            default -> task.getAction();
        };
        String tutor = c.getTutorNome() != null ? c.getTutorNome() : "Tutor #" + c.getTutorId();
        String animal = c.getAnimalNome() != null ? c.getAnimalNome() : "Animal #" + c.getAnimalId();
        String vet = c.getVeterinarioNome() != null ? c.getVeterinarioNome() : "Veterinário #" + c.getVeterinarioId();
        notifications.enviarNotificacao(c.getTutorEmail(), "Consulta veterinária #" + c.getId() + " — " + task.getAction(),
                "Olá, " + tutor + "! Consulta #" + c.getId() + " de " + animal + " com " + vet + ". Serviço: " + c.getServico()
                        + ". Data: " + c.getHorario().getDataHora().format(DATA) + " (Fortaleza). Situação: " + situacao + ".");
    }

    private void retry(IntegrationTask task, Exception e) {
        int attempts = task.getAttempts() + 1;
        String error = abbreviate(e.getClass().getSimpleName() + ": " + e.getMessage());
        if (attempts >= MAX_ATTEMPTS) {
            fail(task, "Esgotou " + MAX_ATTEMPTS + " tentativas. Último erro: " + error);
            return;
        }
        long backoff = Math.min(60, 1L << attempts); // 2s, 4s, 8s ... até 60s
        db.update("UPDATE integration_tasks SET status='PENDING', attempts=?, last_error=?, locked_until=NULL, " +
                  "next_attempt_at=DATE_ADD(NOW(6), INTERVAL " + backoff + " SECOND) WHERE id=?", attempts, error, task.getId());
        log.warn("Tarefa #{} {} falhou (tentativa {}/{}), nova tentativa em {}s: {}",
                task.getId(), task.getAction(), attempts, MAX_ATTEMPTS, backoff, error);
    }

    private void fail(IntegrationTask task, String reason) {
        db.update("UPDATE integration_tasks SET status='FAILED', attempts=attempts+1, last_error=?, locked_until=NULL WHERE id=?",
                abbreviate(reason), task.getId());
        log.error("Tarefa #{} {} da consulta #{} marcada como FAILED: {}", task.getId(), task.getAction(), task.getConsultaId(), reason);
    }

    private static String abbreviate(String text) {
        return text == null ? null : text.length() > 290 ? text.substring(0, 290) + "…" : text;
    }
}
