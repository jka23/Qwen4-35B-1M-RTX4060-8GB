// Offline bridge for the replay client. It never reads a path or calls a network service.
import { readFileSync } from 'node:fs';
import { prepareLookup } from './lookup.mjs';

const { messages, selected } = JSON.parse(readFileSync(0, 'utf8'));
const prepared = prepareLookup(messages, selected.join(','));
process.stdout.write(JSON.stringify(prepared));
