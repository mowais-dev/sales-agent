<?php

use Illuminate\Support\Facades\Route;
use App\Http\Controllers\DashboardController;
use App\Http\Controllers\BotController;
use App\Http\Controllers\ScriptController;
use App\Http\Controllers\AuthController;
use App\Http\Controllers\CallbackController;
use App\Http\Controllers\UnansweredQuestionController;
use App\Http\Controllers\KnowledgeBaseController;

// Authentication Routes
Route::get('/login', [AuthController::class, 'showLoginForm'])->name('login');
Route::post('/login', [AuthController::class, 'login']);
Route::post('/logout', [AuthController::class, 'logout'])->name('logout');

// Direct Callback Ingestion endpoint (accepts POST without web CSRF)
Route::post('/callbacks', [\App\Http\Controllers\ApiController::class, 'saveCallback'])->withoutMiddleware([\Illuminate\Foundation\Http\Middleware\ValidateCsrfToken::class]);

// Protected Application Routes
Route::middleware('auth')->group(function () {
    // Live Control Room & Spectator
    Route::get('/', [DashboardController::class, 'index'])->name('dashboard');
    Route::get('/calls/{call}', [DashboardController::class, 'showCall'])->name('calls.show');

    // Bots CRUD
    Route::resource('bots', BotController::class);

    // Scripts & Tasks CRUD
    Route::resource('scripts', ScriptController::class);

    // Scheduled Customer Callbacks
    Route::get('/callbacks', [CallbackController::class, 'index'])->name('callbacks.index');
    Route::get('/callbacks/export', [CallbackController::class, 'export'])->name('callbacks.export');
    Route::get('/callbacks/{callback}/transcript', [CallbackController::class, 'transcript'])->name('callbacks.transcript');
    Route::put('/callbacks/{callback}', [CallbackController::class, 'update'])->name('callbacks.update');
    Route::delete('/callbacks/{callback}', [CallbackController::class, 'destroy'])->name('callbacks.destroy');

    // Awaiting Answers & Knowledge Base Gaps
    Route::get('/unanswered-questions', [UnansweredQuestionController::class, 'index'])->name('unanswered-questions.index');
    Route::get('/unanswered-questions/export-csv', [UnansweredQuestionController::class, 'exportCsv'])->name('unanswered-questions.export-csv');
    Route::post('/unanswered-questions/audit-pending', [UnansweredQuestionController::class, 'auditPendingCalls'])->name('calls.audit-pending');
    Route::post('/calls/{call}/audit', [UnansweredQuestionController::class, 'auditSingleCall'])->name('calls.audit-single');
    Route::post('/unanswered-questions/{unansweredQuestion}/convert-to-faq', [UnansweredQuestionController::class, 'convertToFaq'])->name('unanswered-questions.convert');
    Route::post('/unanswered-questions/{unansweredQuestion}/dismiss', [UnansweredQuestionController::class, 'dismiss'])->name('unanswered-questions.dismiss');
    Route::post('/unanswered-questions/{unansweredQuestion}/reopen', [UnansweredQuestionController::class, 'reopen'])->name('unanswered-questions.reopen');
    Route::delete('/unanswered-questions/{unansweredQuestion}', [UnansweredQuestionController::class, 'destroy'])->name('unanswered-questions.destroy');
});

// Public Team Knowledge Base Q&A Library (No Login Required - Open for Team Data Collection)
Route::get('/knowledge-base', [KnowledgeBaseController::class, 'index'])->name('knowledge-base.index');
Route::get('/knowledgue-base', fn() => redirect()->route('knowledge-base.index'));
Route::get('/knowledge-base/export-csv', [KnowledgeBaseController::class, 'exportCsv'])->name('knowledge-base.export-csv');
Route::post('/knowledge-base', [KnowledgeBaseController::class, 'store'])->name('knowledge-base.store');
Route::put('/knowledge-base/{knowledgeBase}', [KnowledgeBaseController::class, 'update'])->name('knowledge-base.update');
Route::delete('/knowledge-base/{knowledgeBase}', [KnowledgeBaseController::class, 'destroy'])->name('knowledge-base.destroy');
