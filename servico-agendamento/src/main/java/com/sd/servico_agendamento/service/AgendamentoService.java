package com.sd.servico_agendamento.service;

import com.sd.servico_agendamento.client.UsuariosClient;
import com.sd.servico_agendamento.config.RequestId;
import com.sd.servico_agendamento.model.*;
import com.sd.servico_agendamento.repository.*;
import io.grpc.Status;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.*;

/**
 * Regras de agendamento. Este serviço só lê/escreve as próprias tabelas
 * (consultas, horarios, veterinario_agenda, integration_tasks); dados de usuários
 * e animais vêm da API interna do serviço de usuários (UsuariosClient).
 */
@Service
@RequiredArgsConstructor
public class AgendamentoService {
    private final ConsultaRepository consultas;
    private final HorarioRepository horarios;
    private final IntegrationTaskRepository tasks;
    private final JdbcTemplate db;
    private final UserAuth auth;
    private final UsuariosClient usuarios;

    public static final Map<String, Double> PRECOS = Map.of("Consulta clínica geral", 150.0, "Vacinação", 80.0,
            "Consulta dermatológica", 180.0, "Avaliação odontológica", 160.0, "Consulta de retorno", 60.0);

    private static RuntimeException invalid(String message) {
        return Status.INVALID_ARGUMENT.withDescription(message).asRuntimeException();
    }

    private static LocalDateTime futureDate(String dataHora) {
        LocalDateTime quando;
        try {
            quando = LocalDateTime.parse(dataHora);
        } catch (Exception e) {
            throw invalid("Data e horário inválidos");
        }
        if (!quando.isAfter(LocalDateTime.now())) throw invalid("Escolha um horário futuro");
        return quando;
    }

    /** Serializa operações na agenda de um veterinário (lock numa tabela deste serviço). */
    private void lockAgenda(long veterinarioId) {
        db.update("INSERT IGNORE INTO veterinario_agenda(veterinario_id) VALUES (?)", veterinarioId);
        db.queryForList("SELECT veterinario_id FROM veterinario_agenda WHERE veterinario_id=? FOR UPDATE", veterinarioId);
    }

    private void enqueue(long consultaId, String action) {
        tasks.save(new IntegrationTask(consultaId, action, RequestId.current()));
    }

    @Transactional
    public Consulta agendar(UserAuth.Actor actor, long tutorId, long animalId, long veterinarioId, String servico, String dataHora) {
        if (tutorId == 0) tutorId = actor.id();
        auth.owner(actor, tutorId);
        if (!PRECOS.containsKey(servico)) throw invalid("Serviço veterinário inválido");
        LocalDateTime quando = futureDate(dataHora);

        // Validação com o dono dos dados (serviço de usuários), antes de pegar locks.
        var ctx = usuarios.bookingContext(tutorId, animalId, veterinarioId);
        if (ctx.animal() == null || ctx.animal().tutorId() != tutorId
                || ctx.tutor() == null || !ctx.tutor().active() || !"PATIENT".equals(ctx.tutor().role())) {
            throw invalid("Animal inexistente ou não pertence ao tutor");
        }
        if (ctx.veterinario() == null || !ctx.veterinario().active() || !"DOCTOR".equals(ctx.veterinario().role())) {
            throw invalid("Veterinário inválido");
        }

        lockAgenda(veterinarioId);
        Horario horario = horarios.findByVeterinarioIdAndDataHora(veterinarioId, quando)
                .orElseThrow(() -> invalid("Horário não oferecido"));
        if (!horario.isDisponivel() || consultas.existsOverlapping(veterinarioId, quando.minusMinutes(60), quando.plusMinutes(60))) {
            throw Status.ALREADY_EXISTS.withDescription("Horário indisponível").asRuntimeException();
        }
        if (!horario.getServico().equals(servico)) throw invalid("Serviço não oferecido neste horário");

        horario.setDisponivel(false);
        Consulta consulta = consultas.saveAndFlush(Consulta.builder()
                .tutorId(tutorId).animalId(animalId).veterinarioId(veterinarioId)
                .tutorEmail(ctx.tutor().email()).tutorNome(ctx.tutor().name())
                .animalNome(ctx.animal().name()).veterinarioNome(ctx.veterinario().name())
                .servico(servico).horario(horario).status(StatusConsulta.PENDENTE_VALIDACAO).build());
        enqueue(consulta.getId(), "CRIADA");
        return consulta;
    }

    public Consulta buscar(UserAuth.Actor actor, long id) {
        Consulta consulta = consultas.findById(id)
                .orElseThrow(() -> Status.NOT_FOUND.withDescription("Consulta não encontrada").asRuntimeException());
        auth.owner(actor, consulta.getTutorId());
        return consulta;
    }

    public List<Consulta> listar(UserAuth.Actor actor) {
        return actor.staff() ? consultas.findAll() : consultas.findByTutorId(actor.id());
    }

    public List<Horario> disponiveis(long veterinarioId, String servico) {
        return horarios.findByVeterinarioIdAndServicoAndDisponivelTrue(veterinarioId, servico).stream()
                .filter(h -> h.getDataHora().isAfter(LocalDateTime.now()))
                .sorted(Comparator.comparing(Horario::getDataHora)).toList();
    }

    public Map<String, Object> catalogo() {
        var servicos = PRECOS.entrySet().stream().sorted(Map.Entry.comparingByKey())
                .map(e -> Map.of("nome", e.getKey(), "preco", e.getValue())).toList();
        return Map.of("veterinarios", usuarios.veterinarios(), "servicos", servicos);
    }

    @Transactional
    public Horario publicar(UserAuth.Actor actor, long veterinarioId, String servico, String dataHora) {
        if (!actor.staff()) throw Status.PERMISSION_DENIED.withDescription("Apenas a equipe pode publicar horários").asRuntimeException();
        if (!PRECOS.containsKey(servico)) throw invalid("Serviço inválido");
        LocalDateTime quando = futureDate(dataHora);
        var vet = usuarios.usuario(veterinarioId);
        if (vet == null || !vet.active() || !"DOCTOR".equals(vet.role())) throw invalid("Veterinário inválido");

        lockAgenda(veterinarioId);
        Integer overlapping = db.queryForObject(
                "SELECT COUNT(*) FROM horarios WHERE veterinario_id=? AND data_hora>? AND data_hora<?", Integer.class,
                veterinarioId, quando.minusMinutes(60), quando.plusMinutes(60));
        if (overlapping != null && overlapping > 0) {
            throw Status.ALREADY_EXISTS.withDescription("Já existe uma vaga neste intervalo de 60 minutos").asRuntimeException();
        }
        return horarios.save(Horario.builder().veterinarioId(veterinarioId).servico(servico).dataHora(quando).disponivel(true).build());
    }

    @Transactional
    public Consulta cancelar(UserAuth.Actor actor, long id) {
        Consulta c = consultas.lockById(id)
                .orElseThrow(() -> Status.NOT_FOUND.withDescription("Consulta não encontrada").asRuntimeException());
        auth.owner(actor, c.getTutorId());
        if (c.getStatus() == StatusConsulta.CANCELADA) return c;
        if (c.getStatus() == StatusConsulta.CONCLUIDA) {
            throw Status.FAILED_PRECONDITION.withDescription("Consulta já concluída").asRuntimeException();
        }
        c.setStatus(StatusConsulta.CANCELADA);
        c.getHorario().setDisponivel(true);
        enqueue(c.getId(), "CANCELADA");
        return c;
    }

    /** Chamado pelo serviço de pagamentos (saga) quando o pagamento é aprovado. Idempotente. */
    @Transactional
    public Consulta confirmar(long id, String status) {
        Consulta c = consultas.lockById(id)
                .orElseThrow(() -> Status.NOT_FOUND.withDescription("Consulta não encontrada").asRuntimeException());
        if (!"AGENDADA".equals(status)) throw invalid("Transição não permitida");
        if (c.getStatus() == StatusConsulta.CANCELADA || c.getStatus() == StatusConsulta.CONCLUIDA) {
            throw Status.FAILED_PRECONDITION.withDescription("Consulta não aceita pagamento").asRuntimeException();
        }
        c.setPagamentoStatus("paid");
        if (c.getStatus() != StatusConsulta.AGENDADA) {
            c.setStatus(StatusConsulta.AGENDADA);
            enqueue(id, "CONFIRMADA");
        }
        return c;
    }
}
