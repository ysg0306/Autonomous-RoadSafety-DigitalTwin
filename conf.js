/**
 * Created by Il Yeup, Ahn in KETI on 2017-02-23.
 */

/**
 * Copyright (c) 2018, OCEAN
 * All rights reserved.
 * Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
 * 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
 * 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
 * 3. The name of the author may not be used to endorse or promote products derived from this software without specific prior written permission.
 * THIS SOFTWARE IS PROVIDED BY THE AUTHOR ``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
 */

// Based on the course nCube-Thyme-Nodejs-2.3.3/conf.js.
var randomUUID = require('node:crypto').randomUUID;
var env = process.env;

var conf = {};
var cse = {};
var ae = {};
var cnt_arr = [];
var sub_arr = [];
var acp = {};

conf.useprotocol = 'http';
conf.sim = 'disable';

// build cse
cse.host        = env.MOBIUS_HOST || '127.0.0.1';
cse.port        = env.MOBIUS_PORT || '7579';
cse.name        = env.MOBIUS_CSE || 'Mobius';
cse.id          = '/' + (env.MOBIUS_CSE_ID || 'Mobius2').replace(/^\//, '');
cse.mqttport    = env.MQTT_PORT || '1883';
cse.wsport      = '7577';

// build ae
ae.name         = env.MOBIUS_AE || 'RoadSafetyTwin';
ae.id           = env.MOBIUS_ORIGIN || 'S' + ae.name;
ae.parent       = '/' + cse.name;
ae.appid        = 'A.edu.roadsafetytwin';
ae.port         = env.NCUBE_HTTP_PORT || '9727';
ae.bodytype     = 'json';
ae.tasport      = env.NCUBE_TAS_PORT || '3105';

// build cnt
var count = 0;
cnt_arr[count] = {};
cnt_arr[count].parent = '/' + cse.name + '/' + ae.name;
cnt_arr[count++].name = 'control';

cnt_arr[count] = {};
cnt_arr[count].parent = '/' + cse.name + '/' + ae.name;
cnt_arr[count++].name = 'vision';

cnt_arr[count] = {};
cnt_arr[count].parent = '/' + cse.name + '/' + ae.name;
cnt_arr[count++].name = 'feedback';

// build sub
// The Python vehicle controller creates and owns the vision subscription.
// Leave this array empty to avoid a duplicate nCube subscription.

// build acp
acp.parent = '/' + cse.name + '/' + ae.name;
acp.name = 'acp-' + ae.name;
acp.id = ae.id;

conf.usesecure = 'disable';
if (conf.usesecure === 'enable') {
    cse.mqttport = '8883';
}

conf.cse = cse;
conf.ae = ae;
conf.cnt = cnt_arr;
conf.sub = sub_arr;
conf.acp = acp;

// Preserve the existing TAS/MQTT compatibility settings.
conf.tas = {};
conf.tas.client = { connected: false };
conf.tas.connection = {
    host: env.MQTT_HOST || cse.host,
    port: Number(cse.mqttport),
    endpoint: '',
    clean: true,
    connectTimeout: 4000,
    reconnectPeriod: 4000,
    clientId: 'thyme_' + randomUUID().slice(0, 15),
    username: env.MQTT_USERNAME,
    password: env.MQTT_PASSWORD
};

module.exports = conf;
