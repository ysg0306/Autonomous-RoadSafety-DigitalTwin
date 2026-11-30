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

// Adapted from the course nCube-Thyme-Nodejs-2.3.3/conf.js.
// Preserve the CSE/AE/container/subscription/ACP contract used by thyme.js.
// nCube-Thyme-Nodejs configuration for the road safety simulation.
const { randomUUID } = require('node:crypto');
const env = process.env;

const cse = {
    host: env.MOBIUS_HOST || '127.0.0.1',
    port: env.MOBIUS_PORT || '7579',
    name: env.MOBIUS_CSE || 'Mobius',
    id: '/' + (env.MOBIUS_CSE_ID || 'Mobius2').replace(/^\//, ''),
    mqttport: env.MQTT_PORT || '1883',
    wsport: '7577',
};
const ae = {
    name: env.MOBIUS_AE || 'RoadSafetyTwin',
    id: env.MOBIUS_ORIGIN || 'S' + (env.MOBIUS_AE || 'RoadSafetyTwin'),
    parent: '/' + cse.name,
    appid: 'A.edu.roadsafetytwin',
    port: env.NCUBE_HTTP_PORT || '9727',
    bodytype: 'json',
    tasport: env.NCUBE_TAS_PORT || '3105',
};
const parent = ae.parent + '/' + ae.name;

module.exports = {
    useprotocol: 'http',
    usesecure: 'disable',
    sim: 'disable',
    cse,
    ae,
    cnt: ['control', 'vision', 'feedback'].map(name => ({ name, parent })),
    // The Python twin owns the MQTT subscription to vision.
    sub: [],
    acp: { parent, name: 'acp-' + ae.name, id: ae.id },
    tas: {
        client: { connected: false },
        connection: {
            host: env.MQTT_HOST || cse.host,
            port: Number(cse.mqttport),
            endpoint: '',
            clean: true,
            connectTimeout: 4000,
            reconnectPeriod: 4000,
            clientId: 'thyme_' + randomUUID().slice(0, 15),
            username: env.MQTT_USERNAME,
            password: env.MQTT_PASSWORD,
        },
    },
};
