from email import message
import json
import os
import os
import socket
import threading
import traceback
import time
import argparse


#NOTE Trying to get it to work not quite there yet WIP in TEST=True
#NOTE Dont klnow if the password thing workes we are sendig on UDP so...
# The other stuff dont work either so a bit broken at the moment
# Commands for starting stuf: (target tail -f /tmp/server.log), (target python3 -u /home/alfred/DDoSDetection/lib/DCD/DCD_Server.py > /tmp/server.log 2>&1 &), 
# (mon1 python3 /home/alfred/DDoSDetection/lib/DCD/DCD_Edge.py &), (sudo mn --custom lib/topologies/topology_redundnet.py --topo company)

"""
Setting global variables for the server.
"""

TEST = True #Change between test code and the oter stuff
LISTEN_IP = "0.0.0.0"
LISTEN_PORT_INTRA = 9000
LISTEN_PORT_INTER = 9001
AGGREGATOR_ID = "agg1" # find way to chage so each agg have its own individual one
SHARE_INTERVAL = 10

#Possibly add a password or some kind of authentication to make sure only the right domains can share data with each other.
WHITELIST = True  # Set to True to enable IP whitelisting for inter-domain communication.
PASSWORD_ENABLED = True  # Set to True to enable password authentication for inter-domain communication.

data_lock = threading.Lock()
tree_updated = threading.Event()

"""
Creating a starting point for the tree structure, which will be updated with data received from edge devices and neighboring domains.
"""

previous_data = {
    "Previous_RX_Avr": 0,
    "Previous_TX_Avr": 0,
    "Counter": 0,
    "Previous_rx_packets": [],
    "Previous_tx_packets": []
}
def load_enviornment_variables() -> dict[str, str]:
    secrets_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "secrets.json")
    if not os.path.exists(secrets_path):
        print(f"[CAT SERVER] Warning: {secrets_path} not found. Using empty neighbor list.")
        return {}
    with open(secrets_path, "r", encoding="utf-8") as file:
        return json.load(file).get("neighbors", {})

"""
Receiving and processing data from the edge devices, updating the tree structure, and sharing it with neighboring domains.
"""
def get_data(tree: dict):
    if not TEST:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((LISTEN_IP, LISTEN_PORT_INTRA))
            print(f"Server listening on: {LISTEN_IP}:{LISTEN_PORT_INTRA}")
            
            while True:
                raw_bytes, addr = sock.recvfrom(65535)
                try:
                    alert = json.loads(raw_bytes.decode("utf-8"))
                    required_fields = ["nd_id",
                        "fl_id",
                        "cycle_id",
                        "rx_packets",
                        "tx_packets",
                        "rx_change",
                        "tx_change",
                        "router_status"]
                    if not all(field in alert for field in required_fields):
                        print(f"data missing from {addr[0]}")
                        continue
                    update_tree(tree, alert)
                except Exception as error:
                    print(f"Server Error with packet (get_data). From {addr[0]}: {error!r}")
                    traceback.print_exc()
        
        
        ''' #NOTE Prob remove below
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((LISTEN_IP, LISTEN_PORT_INTRA))
            print(f"[CAT SERVER] Listening on {LISTEN_IP}:{LISTEN_PORT_INTRA}...")

            while True:
                raw_bytes, addr = sock.recvfrom(4096)  # Blocks until a packet arrives
                try:
                    alert = json.loads(raw_bytes.decode("utf-8"))
                    print(f"[CAT SERVER] Received from {addr[0]}: {alert['nd_id']} -> {alert['router_status']}")
                    update_tree(tree, alert)
                except (json.JSONDecodeError, KeyError) as e:
                    print(f"[CAT SERVER] Malformed packet from {addr[0]}: {e}")
                    '''           


"""
Update the tree structure with new data received from edge devices or neighboring domains.

Test is used to change which code to use between two options.
"""
def create_tree() -> dict:
   return {
        "aggregator_id": AGGREGATOR_ID,
        "nodes": {},          # Maps nd_id -> {"fl_id", "up_id", "dn_id"}
        "router_count": 0,
    }

def update_tree(tree, alert):
    if not TEST:
        # Add there to the funciton() previous_data, Curent_Data, 
        """
        Update the tree structure with new data.
        
        Args:
            previous_data (dict): The previous data stored in the tree.
            Curent_Data (dict): The current data to be added to the tree.
        """
        # Update the counter
        previous_data["Counter"] += 1
        
        # Append current data to the lists
        #previous_data["Previous_rx_packets"].append(Curent_Data["rx_packets"])
        #previous_data["Previous_tx_packets"].append(Curent_Data["tx_packets"])
    
    #NOTE Belive it would work better with the below code
    elif TEST:
        node_id = alert["nd_id"]
        interface_id = alert["fl_id"]
        node_key = f"{tree['aggregator_id']}/{node_id}"
        with data_lock:
            if node_key not in tree["nodes"]:
                tree["nodes"][node_key] = {"node_id": node_id, "interfaces": {}}
                tree["router_count"] += 1
            node = tree["nodes"][node_key]
            if interface_id not in node["interfaces"]:
                node["interfaces"][interface_id]={"history": [],"latest":{}}
            interface = node["interfaces"][interface_id]
            
            measurement = {
                "cycle_id": alert["cycle_id"],
                "rx_packets": alert["rx_packets"],
                "tx_packets": alert["tx_packets"],
                "rx_change": alert["rx_change"],
                "tx_change": alert["tx_change"],
                "router_status": alert["router_status"]
            }
            interface["latest"] = measurement
            interface["history"].append(measurement)
            if len(interface["history"]) > 100:
                interface["history"].pop(0)
            tree["router_count"] = len(tree["nodes"])
        tree_updated.set()

"""
Sharing data inter domain 
"""

#Find own domain IP address 
def get_own_domain() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.0.0.1", 80))
            return s.getsockname()[0]
    except OSError as e:
        raise RuntimeError(f"SERVER Error occurred while getting own domain IP: {e}") 
    
    #except Exception as e:
     #   print(f"[CAT SERVER] Error occurred while getting own domain IP: {e}")
      #  return "10.0.0.1"  # Fallback IP        

def share_data_interdomain(tree: dict, neighbor: dict[str, str]) -> None:
    while True:
        time.sleep(SHARE_INTERVAL)
        #tree_updated.wait()
        with data_lock:
            tree_snapshot = json.loads(json.dumps(tree))
            base_message = {
                "message_type": "tree_update", 
                "sender_id": AGGREGATOR_ID, 
                "tree": tree_snapshot
                }
            
            
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                for each_domain, target_password in neighbor.items():
                    message = {**base_message.copy(), "password": target_password}
                    payload = json.dumps(message).encode("utf-8")
                    
                    try:
                        sock.sendto(payload, (each_domain, LISTEN_PORT_INTER))
                        print(f"\nTree shareing working: {each_domain}\n")
                    except Exception as e:
                        print(f"[CAT SERVER] Failed to send tree data to {each_domain}: {e}")
            
            
            #print(f"[CAT SERVER] Tree updated ({tree['router_count']} routers): {tree['nodes']}")
        tree_updated.clear()

"""
Receive and process inter domain data, updating the internal tree structure with information from neighboring domains.
"""
def receive_tree_data(external_tree: dict, neighbor: dict[str, str], own_password: str | None) -> None:
    if not TEST:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((LISTEN_IP, LISTEN_PORT_INTER))  # Use a different port for tree data
            print(f"SERVER Listening for tree data on {LISTEN_IP}:{LISTEN_PORT_INTER}...")

            while True:
                raw_bytes, addr = sock.recvfrom(65535)
                try:
                    tree_data = json.loads(raw_bytes.decode("utf-8"))
                    if WHITELIST:
                        if addr[0] not in neighbor:
                            print(f"[CAT SERVER] Unauthorized tree data from {addr[0]}")
                            continue
                    if PASSWORD_ENABLED:
                        if not own_password or tree_data.get("password") != own_password:
                            print(f"[CAT SERVER] Unauthorized tree data from {addr[0]}")
                            continue
                    with data_lock:
                        combine_tree_data(external_tree, tree_data)
                except (json.JSONDecodeError, KeyError) as e:
                    print(f"[CAT SERVER] Malformed tree packet from {addr[0]}: {e}")
                    
    elif TEST:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    sock.bind((LISTEN_IP, LISTEN_PORT_INTER))  # Use a different port for tree data
                    print(f"SERVER Listening for tree data on {LISTEN_IP}:{LISTEN_PORT_INTER}\n")
                    while True:
                        raw_bytes, addr = sock.recvform(65535)
                        try:
                            tree_data = json.loads(raw_bytes.decode("utf-8"))
                            if tree_data.get("message_type") != "tree_update":
                                continue
                            if WHITELIST and addr[0] not in neighbor:
                                print(f"SERVER Unauthorized tree data from {addr[0]}")
                                continue
                            if PASSWORD_ENABLED:
                                if not own_password or tree_data.get("password") != own_password:
                                    print(f"SERVER invalid password from {addr[0]}")
                                    continue
                            received_tree = tree_data.get("tree")
                            if not isinstance(received_tree, dict):
                                print(f"SERVER Invalid tree received from {addr[0]}")
                                continue
                            if tree_data.get("sender_id") == AGGREGATOR_ID:
                                continue
                            with data_lock:
                                combine_tree_data(external_tree, received_tree)
                        except (json.JSONDecodeError, KeyError, TypeError) as error:
                            print(f"SERVER Malformed tree packet from {addr[0]}: {error}")

def combine_tree_data(external_tree: dict, internal_tree: dict) -> None:
    if not TEST:
            """
            Combine the external tree data with the internal tree data.
            
            Args:
                external_tree (dict): The external tree data received from another domain.
                internal_tree (dict): The internal tree data to be updated.
            """
            # Update the router count
            external_tree["router_count"] = len(external_tree["nodes"])
            
            # Merge nodes
            for nd_id, node_info in internal_tree.get("nodes", {}).items():
                if nd_id not in external_tree["nodes"]:
                    external_tree["nodes"][nd_id] = node_info
                else:
                    # Handle potential conflicts or updates here if necessary
                    pass
            
            # Signal that the tree has been updated
            tree_updated.set()
    elif TEST:
            for node_id, node_info in internal_tree.get("nodes", {}.itmes()):
                if node_id not in external_tree["nodes"]:
                    external_tree["nodes"][node_id] = node_info
                    continue
                existing_node = external_tree["nodes"][node_id]
                for interface_id, interface_info in node_info.get("interfaces", {}).items():
                    if interface_id not in existing_node["interfaces"]:
                        existing_node["interfaces"][interface_id]= interface_info
                        continue
                    existing_interface = existing_node["interfaces"][interface_id]
                    existing_cycles = {
                        measurment["cycle_id"]
                        for measurment in existing_interface["history"]
                                    }
                    for measurment in interface_info.get("history", []):
                        if measurment["cycle_id"] not in existing_cycles:
                            existing_interface["history"].append(measurment)
                    existing_interface["history"] = (
                        existing_interface["history"][-100:]
                    )
                    if existing_interface["history"]:
                        existing_interface["latest"] = existing_interface["history"][-1]
                        
            external_tree["router_count"] = len(external_tree["nodes"])
            tree_updated.set()

if __name__ == "__main__":
    
    """
    Setting up the starting parameters
    """
    env_vars = load_enviornment_variables()
    own_domain = get_own_domain()
    own_password = env_vars.get(own_domain)
    neighbor = {ip: pwd for ip, pwd in env_vars.items() if ip != own_domain}
    print(f"[CAT SERVER] Environment variables: {env_vars}")
    tree = create_tree()
    # Start both threads ONCE before keeping the main thread alive
    
    """
    Creating and starting threads for receiving data from edge devices, sharing data with neighboring domains, and receiving tree data from other domains. The main thread is kept alive to allow the server to continue running.
    """
    receiver_thread = threading.Thread(target=get_data, args=(tree,), daemon=True)
    sharer_thread = threading.Thread(target=share_data_interdomain, args=(tree, neighbor), daemon=True)
    
    tree_receiver_thread = threading.Thread(target=receive_tree_data, args=(tree, neighbor, own_password), daemon=True)

    receiver_thread.start()
    print("Server started\n")
    sharer_thread.start()
    
    tree_receiver_thread.start()

    # Keep main thread alive
    receiver_thread.join()