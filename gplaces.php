<?php
// TERRAZASCONSOL: bares y restaurantes de Google Places (con dato de terraza) para un recuadro.
// La clave está fuera de la carpeta pública: domains/ketch.es/terrazas_google.php
// Caché por celdas (~300 m) durante 30 días y tope mensual de consultas para no salir del cupo gratuito.
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

// Carpeta privada compartida por todas las direcciones de la herramienta (fuera de la parte pública)
$base = dirname(__DIR__, 2);
if (($k = strpos(__DIR__, '/domains/')) !== false && is_dir(substr(__DIR__, 0, $k) . '/domains/ketch.es')) $base = substr(__DIR__, 0, $k) . '/domains/ketch.es';
$cfgFile = $base . '/terrazas_google.php';
$cacheDir = $base . '/terrazas_gcache';
$budgetFile = $base . '/terrazas_gbudget.json';

function out($d, $code = 200) { http_response_code($code); echo json_encode($d, JSON_UNESCAPED_UNICODE); exit; }

if (!is_file($cfgFile)) out(['error' => 'Falta la clave de Google en el servidor', 'places' => []]);
$cfg = include $cfgFile;
$key = $cfg['key'] ?? '';
$cap = (int)($cfg['cap'] ?? 900);
if ($key === '') out(['error' => 'Clave vacía', 'places' => []]);

if (isset($_GET['stats'])) {   // resumen de consumo, sin consultar a Google
    $b = is_file($budgetFile) ? json_decode((string)file_get_contents($budgetFile), true) : null;
    $mes = date('Y-m');
    $used = (is_array($b) && ($b['month'] ?? '') === $mes) ? (int)$b['calls'] : 0;
    $n2 = count(glob($cacheDir . '/c2_*.json') ?: []); $n1 = count(glob($cacheDir . '/c_*.json') ?: []);
    $last = 0; foreach (glob($cacheDir . '/c2_*.json') ?: [] as $f) $last = max($last, filemtime($f));
    out(['mes' => $mes, 'consultas_usadas' => $used, 'tope_mensual' => $cap, 'quedan' => max(0, $cap - $used),
         'zonas_guardadas_con_nota' => $n2, 'zonas_guardadas_antiguas_sin_nota' => $n1,
         'ultima_consulta_nueva' => $last ? date('Y-m-d H:i', $last) : null]);
}
$s = (float)($_GET['s'] ?? 0); $w = (float)($_GET['w'] ?? 0);
$n = (float)($_GET['n'] ?? 0); $e = (float)($_GET['e'] ?? 0);
if (!($n > $s && $e > $w) || $n - $s > 0.025 || $e - $w > 0.03) out(['error' => 'Zona no válida o demasiado grande', 'places' => []], 400);

if (!is_dir($cacheDir)) @mkdir($cacheDir, 0700, true);
const CLAT = 0.0027;   // ~300 m
const CLON = 0.0035;   // ~300 m en la latitud de España
const TTL = 30 * 86400;
const TYPES = ['restaurant', 'bar', 'cafe', 'coffee_shop', 'pub', 'wine_bar', 'ice_cream_shop'];
const MASK = 'places.id,places.displayName,places.location,places.outdoorSeating,places.primaryType,places.googleMapsUri,places.rating,places.userRatingCount';

// Presupuesto mensual
$month = date('Y-m');
$budget = is_file($budgetFile) ? json_decode((string)file_get_contents($budgetFile), true) : null;
if (!is_array($budget) || ($budget['month'] ?? '') !== $month) $budget = ['month' => $month, 'calls' => 0];

function request_many($circles, $key) {
    $mh = curl_multi_init(); $hs = [];
    foreach ($circles as $k => $c) {
        $body = json_encode(['includedTypes' => TYPES, 'maxResultCount' => 20, 'rankPreference' => 'DISTANCE',
            'locationRestriction' => ['circle' => ['center' => ['latitude' => $c[0], 'longitude' => $c[1]], 'radius' => $c[2]]]]);
        $h = curl_init('https://places.googleapis.com/v1/places:searchNearby');
        curl_setopt_array($h, [CURLOPT_POST => true, CURLOPT_POSTFIELDS => $body, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 20,
            CURLOPT_HTTPHEADER => ['Content-Type: application/json', 'X-Goog-Api-Key: ' . $key, 'X-Goog-FieldMask: ' . MASK]]);
        curl_multi_add_handle($mh, $h); $hs[$k] = $h;
    }
    do { $st = curl_multi_exec($mh, $run); if ($run) curl_multi_select($mh, 1); } while ($run && $st == CURLM_OK);
    $res = [];
    foreach ($hs as $k => $h) {
        $j = json_decode((string)curl_multi_getcontent($h), true);
        $res[$k] = is_array($j) ? $j : ['error' => ['message' => 'sin respuesta']];
        curl_multi_remove_handle($mh, $h); curl_close($h);
    }
    curl_multi_close($mh);
    return $res;
}
function simplify($p) {
    return ['id' => $p['id'] ?? '', 'name' => $p['displayName']['text'] ?? '', 'lat' => round($p['location']['latitude'] ?? 0, 6),
        'lon' => round($p['location']['longitude'] ?? 0, 6), 'terr' => array_key_exists('outdoorSeating', $p) ? (bool)$p['outdoorSeating'] : null,
        'type' => $p['primaryType'] ?? '', 'uri' => $p['googleMapsUri'] ?? '',
        'rating' => isset($p['rating']) ? (float)$p['rating'] : null, 'nr' => (int)($p['userRatingCount'] ?? 0)];
}

$cells = [];
for ($i = (int)floor($s / CLAT); $i <= (int)floor($n / CLAT); $i++)
    for ($j = (int)floor($w / CLON); $j <= (int)floor($e / CLON); $j++) $cells[] = [$i, $j];

$places = []; $todo = []; $errors = []; $fallback = [];
foreach ($cells as [$i, $j]) {
    $f = "$cacheDir/c2_{$i}_{$j}.json";
    if (is_file($f) && time() - filemtime($f) < TTL) {
        foreach ((array)json_decode((string)file_get_contents($f), true) as $p) $places[$p['id']] = $p;
    } else $todo[] = [$i, $j];
    $old = "$cacheDir/c_{$i}_{$j}.json";   // caché anterior (sin nota), por si no queda presupuesto
    if (!is_file($f) && is_file($old)) $fallback[] = $old;
}
$pending = 0;
if ($todo) {
    $left = $cap - $budget['calls'];
    $todo = array_slice($todo, 0, 40);
    if ($left < count($todo)) { $pending = count($todo) - max(0, $left); $todo = array_slice($todo, 0, max(0, $left)); }
    // 1ª pasada: un círculo por celda
    $circ = [];
    foreach ($todo as $k => [$i, $j]) $circ[$k] = [($i + .5) * CLAT, ($j + .5) * CLON, 215];
    $r1 = $circ ? request_many($circ, $key) : [];
    $budget['calls'] += count($circ);
    // 2ª pasada: celdas saturadas (20 resultados) se dividen en cuatro
    $sub = []; $subOf = [];
    foreach ($r1 as $k => $r) {
        if (isset($r['error'])) { $errors[] = $r['error']['message'] ?? 'error'; continue; }
        if (count($r['places'] ?? []) >= 20 && $budget['calls'] + count($sub) + 4 <= $cap) {
            [$i, $j] = $todo[$k];
            foreach ([[.25, .25], [.25, .75], [.75, .25], [.75, .75]] as $q) { $sub[] = [($i + $q[0]) * CLAT, ($j + $q[1]) * CLON, 110]; $subOf[] = $k; }
        }
    }
    $r2 = $sub ? request_many($sub, $key) : [];
    $budget['calls'] += count($sub);
    $byCell = [];
    foreach ($r1 as $k => $r) foreach ($r['places'] ?? [] as $p) $byCell[$k][] = simplify($p);
    foreach ($r2 as $m => $r) foreach ($r['places'] ?? [] as $p) $byCell[$subOf[$m]][] = simplify($p);
    foreach ($todo as $k => [$i, $j]) {
        if (isset($r1[$k]['error'])) continue;
        $keep = [];
        foreach ($byCell[$k] ?? [] as $p) {
            if ($p['lat'] >= $i * CLAT && $p['lat'] < ($i + 1) * CLAT && $p['lon'] >= $j * CLON && $p['lon'] < ($j + 1) * CLON) $keep[$p['id']] = $p;
        }
        file_put_contents("$cacheDir/c2_{$i}_{$j}.json", json_encode(array_values($keep), JSON_UNESCAPED_UNICODE));
        foreach ($keep as $id => $p) $places[$id] = $p;
    }
    file_put_contents($budgetFile, json_encode($budget));
}
if ($pending > 0 || $errors) {
    foreach ($fallback as $old) foreach ((array)json_decode((string)file_get_contents($old), true) as $p) if (!isset($places[$p['id']])) $places[$p['id']] = $p;
}
$list = [];
foreach ($places as $p) if ($p['lat'] >= $s && $p['lat'] <= $n && $p['lon'] >= $w && $p['lon'] <= $e) $list[] = $p;
out(['places' => $list, 'budget' => ['used' => $budget['calls'], 'cap' => $cap], 'pending' => $pending,
    'errors' => array_values(array_unique($errors))]);
