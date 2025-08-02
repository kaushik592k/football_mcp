# MCP Sports Server

A Model Context Protocol server for football (soccer) information using TheSportsDB API and OpenAI.

## Features
- Natural language processing for sports queries
- Team, player, and match information lookup
- OpenAI-powered request analysis
- Docker container support

## Setup

1. Clone the repository
2. Create `.env` file with your API keys
3. Build and run with Docker:

```bash
docker build -t mcp-sports-server .
docker run -p 5000:5000 --env-file .env mcp-sports-server