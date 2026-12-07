package com.sd.servico_agendamento.service;
import com.sd.servico_agendamento.repository.*;
import com.sd.servico_agendamento.client.PagamentoClient;
import com.sd.servico_agendamento.dto.PagamentoRequestDTO;
import com.sd.servico_agendamento.messaging.NotificationProducer;
import org.springframework.stereotype.Component;
import org.springframework.scheduling.annotation.Scheduled;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.jdbc.core.JdbcTemplate;
import java.time.format.DateTimeFormatter;

@Component @RequiredArgsConstructor @Slf4j
public class IntegrationWorker {
    private final IntegrationTaskRepository tasks;
    private final ConsultaRepository consultas;
    private final PagamentoClient pagamentos;
    private final NotificationProducer notifications;
    private final JdbcTemplate db;
    @Scheduled(fixedDelay=3000,initialDelay=5000)
    public void process() {
        for(var task:tasks.findTop20ByProcessedFalseOrderByIdAsc()) {
            try {
                var c=consultas.findById(task.getConsultaId()).orElseThrow();
                if(task.getAction().equals("CRIADA")) pagamentos.solicitarPagamento(PagamentoRequestDTO.builder().agendamentoId(c.getId())
                    .total(AgendamentoService.PRECOS.get(c.getServico())).paymentMethod("pix_simulado").customerEmail(c.getTutorEmail()).build());
                if(task.getAction().equals("CANCELADA")) pagamentos.cancelar(c.getId());
                String tutor=name("app_users",c.getTutorId(),"Tutor #"+c.getTutorId());
                String animal=name("animais",c.getAnimalId(),"Animal #"+c.getAnimalId());
                String vet=name("app_users",c.getVeterinarioId(),"Veterinário #"+c.getVeterinarioId());
                String action=switch(task.getAction()) {case "CRIADA" -> "criada, aguardando pagamento"; case "CONFIRMADA" -> "confirmada"; case "CANCELADA" -> "cancelada"; default -> task.getAction();};
                notifications.enviarNotificacao(c.getTutorEmail(),"Consulta veterinária #"+c.getId()+" — "+task.getAction(),
                    "Olá, "+tutor+"! Consulta #"+c.getId()+" de "+animal+" com "+vet+". Serviço: "+c.getServico()+
                    ". Data: "+c.getHorario().getDataHora().format(DateTimeFormatter.ofPattern("dd/MM/yyyy 'às' HH:mm"))+" (Fortaleza). Situação: "+action+".");
                task.setProcessed(true);
                tasks.save(task);
            } catch(Exception error) {
                task.setAttempts(task.getAttempts()+1); tasks.save(task);
                log.warn("Integração pendente {}: {}",task.getId(),error.getClass().getSimpleName());
                // Preserva a ordem: cancelamento nunca ultrapassa criação ainda pendente.
                break;
            }
        }
    }
    private String name(String table,long id,String fallback) {
        // table é uma constante interna, nunca recebida de uma requisição.
        var names=db.queryForList("SELECT name FROM "+table+" WHERE id=?",String.class,id);
        return names.isEmpty()?fallback:names.getFirst();
    }
}
