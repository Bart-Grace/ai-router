<?php

use Illuminate\Support\Facades\Schedule;

Schedule::command('app:retry-undelivered')->everyFifteenMinutes();
Schedule::command('app:report-undelivered')->dailyAt('08:00');
