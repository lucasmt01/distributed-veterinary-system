package com.sd.servico_agendamento.service;

import com.sd.servico_agendamento.model.*;
import com.sd.servico_agendamento.repository.*;
import io.grpc.Status;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.jdbc.core.JdbcTemplate;
import java.time.LocalDateTime;
import java.util.*;

@Service @RequiredArgsConstructor
public class AgendamentoService {
    private final ConsultaRepository consultas;
    private final HorarioRepository horarios;
    private final IntegrationTaskRepository tasks;
    private final JdbcTemplate db;
    private final UserAuth auth;
    public static final Map<String,Double> PRECOS = Map.of("Consulta clínica geral",150.0,"Vacinação",80.0,
        "Consulta dermatológica",180.0,"Avaliação odontológica",160.0,"Consulta de retorno",60.0);

    @Transactional
    public Consulta agendar(UserAuth.Actor actor, long tutorId, long animalId, long veterinarioId, String servico, String dataHora) {
        if (tutorId == 0) tutorId = actor.id();
        auth.owner(actor, tutorId);
        var animais = db.queryForList("SELECT a.id FROM animais a JOIN app_users u ON u.id=a.tutor_id WHERE a.id=? AND a.tutor_id=? AND u.active=1 AND u.role='PATIENT'",animalId,tutorId);
        if (animais.isEmpty()) throw Status.INVALID_ARGUMENT.withDescription("Animal inexistente ou não pertence ao tutor").asRuntimeException();
        if (!PRECOS.containsKey(servico)) throw Status.INVALID_ARGUMENT.withDescription("Serviço veterinário inválido").asRuntimeException();
        // Serializa reservas do veterinário, incluindo horários próximos.
        if (db.queryForList("SELECT id FROM app_users WHERE id=? AND role='DOCTOR' AND active=1 FOR UPDATE",veterinarioId).isEmpty())
            throw Status.INVALID_ARGUMENT.withDescription("Veterinário inválido").asRuntimeException();
        LocalDateTime quando;
        try { quando=LocalDateTime.parse(dataHora); } catch (Exception e) {
            throw Status.INVALID_ARGUMENT.withDescription("Data e horário inválidos").asRuntimeException();
        }
        if (!quando.isAfter(LocalDateTime.now())) throw Status.INVALID_ARGUMENT.withDescription("Escolha um horário futuro").asRuntimeException();
        Horario horario=horarios.findByVeterinarioIdAndDataHora(veterinarioId,quando)
            .orElseThrow(()->Status.INVALID_ARGUMENT.withDescription("Horário não oferecido").asRuntimeException());
        if (!horario.isDisponivel() || consultas.existsOverlapping(veterinarioId,quando.minusMinutes(60),quando.plusMinutes(60)))
            throw Status.ALREADY_EXISTS.withDescription("Horário indisponível").asRuntimeException();
        if (!horario.getServico().equals(servico)) throw Status.INVALID_ARGUMENT.withDescription("Serviço não oferecido neste horário").asRuntimeException();
        String email=db.queryForObject("SELECT email FROM app_users WHERE id=?",String.class,tutorId);
        horario.setDisponivel(false);
        Consulta consulta=consultas.saveAndFlush(Consulta.builder().tutorId(tutorId).animalId(animalId).tutorEmail(email)
            .veterinarioId(veterinarioId).servico(servico).horario(horario).status(StatusConsulta.PENDENTE_VALIDACAO).build());
        tasks.save(new IntegrationTask(consulta.getId(),"CRIADA"));
        return consulta;
    }

    public Consulta buscar(UserAuth.Actor actor, long id) {
        Consulta consulta=consultas.findById(id).orElseThrow(()->Status.NOT_FOUND.withDescription("Consulta não encontrada").asRuntimeException());
        auth.owner(actor,consulta.getTutorId());
        return consulta;
    }
    public List<Consulta> listar(UserAuth.Actor actor) {
        return actor.staff()?consultas.findAll():consultas.findByTutorId(actor.id());
    }
    public List<Horario> disponiveis(long veterinarioId,String servico) {
        return horarios.findByVeterinarioIdAndServicoAndDisponivelTrue(veterinarioId,servico).stream()
            .filter(h->h.getDataHora().isAfter(LocalDateTime.now())).sorted(Comparator.comparing(Horario::getDataHora)).toList();
    }
    public Map<String,Object> catalogo() {
        var veterinarios=db.queryForList("SELECT id,name,specialty,crm AS crmv FROM app_users WHERE role='DOCTOR' AND active=1 ORDER BY name");
        var servicos=PRECOS.entrySet().stream().sorted(Map.Entry.comparingByKey()).map(e->Map.of("nome",e.getKey(),"preco",e.getValue())).toList();
        return Map.of("veterinarios",veterinarios,"servicos",servicos);
    }
    @Transactional
    public Horario publicar(UserAuth.Actor actor,long veterinarioId,String servico,String dataHora) {
        if(!actor.staff()) throw Status.PERMISSION_DENIED.withDescription("Apenas a equipe pode publicar horários").asRuntimeException();
        if(!PRECOS.containsKey(servico)) throw Status.INVALID_ARGUMENT.withDescription("Serviço inválido").asRuntimeException();
        LocalDateTime quando;
        try {quando=LocalDateTime.parse(dataHora);} catch(Exception e) {throw Status.INVALID_ARGUMENT.withDescription("Data inválida").asRuntimeException();}
        if(!quando.isAfter(LocalDateTime.now())) throw Status.INVALID_ARGUMENT.withDescription("Escolha um horário futuro").asRuntimeException();
        if(db.queryForList("SELECT id FROM app_users WHERE id=? AND role='DOCTOR' AND active=1 FOR UPDATE",veterinarioId).isEmpty())
            throw Status.INVALID_ARGUMENT.withDescription("Veterinário inválido").asRuntimeException();
        Integer overlapping=db.queryForObject("SELECT COUNT(*) FROM horarios WHERE veterinario_id=? AND data_hora>? AND data_hora<?",Integer.class,
            veterinarioId,quando.minusMinutes(60),quando.plusMinutes(60));
        if(overlapping!=null && overlapping>0) throw Status.ALREADY_EXISTS.withDescription("Já existe uma vaga neste intervalo de 60 minutos").asRuntimeException();
        return horarios.save(Horario.builder().veterinarioId(veterinarioId).servico(servico).dataHora(quando).disponivel(true).build());
    }
    @Transactional
    public Consulta cancelar(UserAuth.Actor actor,long id) {
        Consulta c=consultas.lockById(id).orElseThrow(()->Status.NOT_FOUND.withDescription("Consulta não encontrada").asRuntimeException());
        auth.owner(actor,c.getTutorId());
        if(c.getStatus()==StatusConsulta.CANCELADA) return c;
        if(c.getStatus()==StatusConsulta.CONCLUIDA) throw Status.FAILED_PRECONDITION.withDescription("Consulta já concluída").asRuntimeException();
        c.setStatus(StatusConsulta.CANCELADA);
        c.getHorario().setDisponivel(true);
        tasks.save(new IntegrationTask(c.getId(),"CANCELADA"));
        return c;
    }
    @Transactional
    public Consulta confirmar(long id,String status) {
        Consulta c=consultas.lockById(id).orElseThrow(()->Status.NOT_FOUND.withDescription("Consulta não encontrada").asRuntimeException());
        if(!"AGENDADA".equals(status)) throw Status.INVALID_ARGUMENT.withDescription("Transição não permitida").asRuntimeException();
        if(c.getStatus()==StatusConsulta.CANCELADA || c.getStatus()==StatusConsulta.CONCLUIDA)
            throw Status.FAILED_PRECONDITION.withDescription("Consulta não aceita pagamento").asRuntimeException();
        if(c.getStatus()!=StatusConsulta.AGENDADA) {
            c.setStatus(StatusConsulta.AGENDADA);
            tasks.save(new IntegrationTask(id,"CONFIRMADA"));
        }
        return c;
    }
}
