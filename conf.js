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
