<?php

\Illuminate\Support\Facades\Artisan::command('notifications:work', function () {
    while (true) {
        try {
            $events=\Illuminate\Support\Facades\DB::table('payment_events')->where('processed',false)->orderBy('id')->limit(20)->get();
            foreach($events as $event) {
                $publisher=new \App\Services\RabbitMQService();
                try {
                    $publisher->publishToExchange('notificacoes_exchange','sd/notificacoes',json_decode($event->payload,true));
                    \Illuminate\Support\Facades\DB::table('payment_events')->where('id',$event->id)->update(['processed'=>true]);
                } finally { $publisher->close(); }
            }
        } catch (\Throwable $error) { $this->warn('Evento de pagamento pendente: '.get_class($error)); }
        sleep(3);
    }
});

use Illuminate\Foundation\Inspiring;
use Illuminate\Support\Facades\Artisan;

Artisan::command('inspire', function () {
    $this->comment(Inspiring::quote());
})->purpose('Display an inspiring quote');
