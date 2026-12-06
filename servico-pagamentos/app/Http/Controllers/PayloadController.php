<?php
namespace App\Http\Controllers;
use Illuminate\Http\Request;
use App\Models\Payload;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\DB;

class PayloadController extends Controller
{
    private function internal(Request $request): void {
        $expected=env('INTERNAL_SERVICE_TOKEN');
        abort_unless(is_string($expected) && strlen($expected)>=16 && hash_equals($expected, (string)$request->header('X-Service-Token')),403,'Credencial de serviço inválida');
    }
    private function authorizeTutor(Request $request, Payload $payment): void {
        $result=Http::timeout(5)->post(env('USUARIOS_URL').'/users/verify-token',['token'=>$request->bearerToken()]);
        abort_unless($result->successful(),401,'Sessão inválida');
        $actor=$result->json('payload');
        $consulta=DB::table('consultas')->where('id',$payment->agendamento_id)->first();
        abort_unless($consulta && ($consulta->tutor_id==$actor['user_id'] || in_array($actor['role'],['administrador','recepcionista'])),403,'Acesso negado');
    }
    private function event(Payload $payment, string $event): void {
        $context=DB::table('consultas as c')->leftJoin('animais as a','a.id','=','c.animal_id')
            ->leftJoin('app_users as t','t.id','=','c.tutor_id')->leftJoin('app_users as v','v.id','=','c.veterinario_id')
            ->join('horarios as h','h.id','=','c.horario_id')->where('c.id',$payment->agendamento_id)
            ->select('t.name as tutor','a.name as animal','v.name as vet','c.servico','h.data_hora')->first();
        $labels=['pending'=>'aguardando pagamento','paid'=>'pago (simulado)','cancelled'=>'cancelado','refunded'=>'estornado (simulado)'];
        $detail=$context ? ' Tutor: '.$context->tutor.'. Animal: '.($context->animal ?? 'indisponível').'. Veterinário: '.($context->vet ?? 'indisponível').
            '. Serviço: '.$context->servico.'. Data: '.\Carbon\Carbon::parse($context->data_hora)->format('d/m/Y H:i').' (Fortaleza).' : '';
        $amount=number_format((float)$payment->total,2,',','.');
        DB::table('payment_events')->insert(['payload'=>json_encode([
            'email'=>$payment->customer_email,'assunto'=>"Pagamento veterinário #{$payment->id} — {$event}",
            'mensagem'=>"Consulta #{$payment->agendamento_id}: pagamento simulado de R$ {$amount}. Situação: {$labels[$event]}.".$detail,
            'consulta_id'=>$payment->agendamento_id,'payment_id'=>$payment->id,'event'=>$event
        ]),'created_at'=>now(),'updated_at'=>now()]);
    }
    public function store(Request $request) {
        $this->internal($request);
        $data=$request->validate(['agendamento_id'=>'required|integer|min:1','total'=>'required|numeric|min:0|max:999999',
            'payment_method'=>'required|in:pix_simulado','customer_email'=>'required|email|max:100']);
        return DB::transaction(function() use($data) {
            abort_unless(DB::table('consultas')->where('id',$data['agendamento_id'])->exists(),422,'Consulta inexistente');
            $payment=Payload::firstOrCreate(['agendamento_id'=>$data['agendamento_id']],$data+['status'=>'pending']);
            if($payment->wasRecentlyCreated) $this->event($payment,'pending');
            return response()->json($payment,$payment->wasRecentlyCreated?201:200);
        });
    }
    public function show(Request $request,string $id) {
        $payment=Payload::findOrFail($id);$this->authorizeTutor($request,$payment);
        return response()->json($payment);
    }
    public function pay(Request $request,string $id) {
        $payment=Payload::findOrFail($id);$this->authorizeTutor($request,$payment);
        return DB::transaction(function() use($id) {
            $payment=Payload::whereKey($id)->lockForUpdate()->firstOrFail();
            abort_if(in_array($payment->status,['cancelled','refunded']),409,'Consulta cancelada');
            if($payment->status==='paid') return response()->json(['payload'=>$payment,'message'=>'Pagamento já confirmado']);
            $result=Http::timeout(10)->withHeaders(['X-Service-Token'=>env('INTERNAL_SERVICE_TOKEN')])->put(
                env('AGENDAMENTO_URL')."/api/agendamentos/{$payment->agendamento_id}/status?status=AGENDADA");
            abort_unless($result->successful(),$result->status()===409?409:503,'Não foi possível confirmar a consulta');
            $payment->update(['status'=>'paid']);$this->event($payment,'paid');
            return response()->json(['payload'=>$payment,'message'=>'Pagamento simulado confirmado']);
        });
    }
    public function cancel(Request $request,string $id) {
        $this->internal($request);
        return DB::transaction(function() use($id) {
            $payment=Payload::where('agendamento_id',$id)->lockForUpdate()->firstOrFail();
            if(!in_array($payment->status,['cancelled','refunded'])) {
                $payment->update(['status'=>$payment->status==='paid'?'refunded':'cancelled']);
                $this->event($payment,$payment->status);
            }
            return response()->json($payment);
        });
    }
}
