import os
from flask import Flask, request, jsonify
import requests
import openai
import re
import json
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

SPORTSDB_BASE_URL = "https://www.thesportsdb.com/api/v1/json"
SPORTSDB_API_KEY = os.getenv('SPORTSDB_API_KEY', '123')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')

openai.api_key = OPENAI_API_KEY

def analyze_request_with_openai(user_input):
    """Use OpenAI to determine the request type and extract entities"""
    prompt = f"""
    Analyze this sports request and respond in JSON format with:
    - "request_type": "team", "event", or "player"
    - "entity_name": the main entity being requested
    - "sport": the sport being referenced (only return football/soccer for this system)
    
    Request: {user_input}
    
    Example responses:
    {{"request_type": "team", "entity_name": "Arsenal", "sport": "football"}}
    {{"request_type": "event", "entity_name": "Arsenal vs Chelsea", "sport": "football"}}
    {{"request_type": "player", "entity_name": "Danny Welbeck", "sport": "football"}}
    """
    
    try:
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        app.logger.error(f"OpenAI error: {str(e)}")
        return simple_parse_request(user_input)

def simple_parse_request(user_input):
    """Fallback parsing without OpenAI"""
    user_input = user_input.lower()
    result = {"sport": "football"}
    
    # Player detection
    player_pattern = r"(?:player|name is|called)\s+([A-Za-z\s]+)"
    match = re.search(player_pattern, user_input)
    if match:
        result["request_type"] = "player"
        result["entity_name"] = match.group(1).strip().title()
        return result
    
    # Event detection
    teams_pattern = r"([A-Za-z]+)\s+(?:vs|versus)\s+([A-Za-z]+)"
    match = re.search(teams_pattern, user_input)
    if match:
        result["request_type"] = "event"
        result["entity_name"] = f"{match.group(1).title()} vs {match.group(2).title()}"
        return result
    
    # Team detection
    team_words = ["team", "club", "squad", "standings", "table"]
    if any(word in user_input for word in team_words):
        parts = user_input.split(next(word for word in team_words if word in user_input))
        if len(parts) > 0:
            team_name = re.findall(r'([A-Z][a-z]+)', parts[0])
            if team_name:
                result["request_type"] = "team"
                result["entity_name"] = team_name[-1]
                return result
    
    # Final fallback
    team_name = re.findall(r'([A-Z][a-z]+)', user_input)
    if team_name:
        result["request_type"] = "team"
        result["entity_name"] = team_name[0]
    else:
        result["request_type"] = "team"
        result["entity_name"] = "Arsenal"
    
    return result

def format_entity_name(entity_name, request_type):
    """Format entity names for TheSportsDB API"""
    formatted = entity_name.replace(" ", "_").replace("-", "_")
    return formatted

@app.route('/mcp/sports', methods=['POST'])
def handle_sports_request():
    try:
        if not request.json or 'text' not in request.json:
            return jsonify({'error': 'Missing text parameter'}), 400
            
        user_input = request.json['text']
        analysis = analyze_request_with_openai(user_input)
        
        if analysis.get('sport', '').lower() not in ['football', 'soccer']:
            return jsonify({'error': 'Only football/soccer is supported'}), 400
        
        entity_name = format_entity_name(analysis['entity_name'], analysis['request_type'])
        
        # Build API URL
        if analysis['request_type'] == "team":
            url = f"{SPORTSDB_BASE_URL}/{SPORTSDB_API_KEY}/searchteams.php?t={entity_name}"
            response_key = "teams"
        elif analysis['request_type'] == "event":
            url = f"{SPORTSDB_BASE_URL}/{SPORTSDB_API_KEY}/searchevents.php?e={entity_name}"
            response_key = "event"
        elif analysis['request_type'] == "player":
            url = f"{SPORTSDB_BASE_URL}/{SPORTSDB_API_KEY}/searchplayers.php?p={entity_name}"
            response_key = "player"
        else:
            return jsonify({'error': 'Unknown request type'}), 400
        
        # Call TheSportsDB API
        response = requests.get(url)
        data = response.json()
        
        # Process response
        if data.get(response_key):
            comprehensive_resp = generate_comprehensive_response(analysis['request_type'], data.get(response_key))
            return jsonify(comprehensive_resp)
        else:
            return jsonify({
                'status': 'not_found',
                'message': 'No results found',
                'entity': analysis['entity_name']
            })
            
    except Exception as e:
        app.logger.error(f"Error processing request: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    
def generate_comprehensive_response(request_type, api_response):
    """Generate a natural language summary using OpenAI"""
    try:
        if request_type == "player":
            player_data = api_response.get('player', [{}])[0]
            prompt = f"""
            Summarize this football player's information in a comprehensive paragraph:
            
            Player Name: {player_data.get('strPlayer', 'Unknown')}
            Current Team: {player_data.get('strTeam', 'No team')}            
            Provide a 1-2 sentence summary highlighting key details in natural language.
            """
            
        elif request_type == "team":
            team_data = api_response.get('teams', [{}])[0]
            prompt = f"""
            Summarize this football club in a comprehensive paragraph:
            
            Team Name: {team_data.get('strTeam', 'Unknown')}
            Description: {team_data.get('strDescriptionEN', 'No description available')[:500]}...
            
            Highlight the club's history, achievements, and notable characteristics in 4-5 sentences.
            """
            
        elif request_type == "event":
            event_data = api_response.get('events', [{}])[0]
            prompt = f"""
            Summarize this football match in a comprehensive paragraph:
            
            Event: {event_data.get('strEvent', 'Unknown match')}
            League: {event_data.get('strLeague', 'Unknown league')}
            Venue: {event_data.get('strVenue', 'Unknown venue')}
            Home Team: {event_data.get('strHomeTeam', 'Unknown')} (Score: {event_data.get('intHomeScore', '?')})
            Away Team: {event_data.get('strAwayTeam', 'Unknown')} (Score: {event_data.get('intAwayScore', '?')})
            Round: {event_data.get('intRound', 'Unknown round')}
            
            Provide a match summary including teams, scores, and competition context in 4-5 sentences.
            """
        else:
            return api_response  # Return raw data if unknown type

        # Call OpenAI API
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        
        return {
            "summary": response.choices[0].message.content.strip(),
            "raw_data": api_response 
        }
        
    except Exception as e:
        app.logger.error(f"OpenAI summarization error: {str(e)}")
        return api_response
    
@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({'status': 'healthy'})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.getenv('SERVER_PORT', 5000)))