from mininet.net import Mininet
from mininet.node import Host

class ExternalBehaviour:
    net: Mininet
    benign_hosts: int
    malicious_hosts: int
    border_hosts: list[Host]
    edge_router: Host
    edge_router_ip: str
    phases: list[tuple[int, int]] # duration, rate for each phase

    def __init__(
        self,
        net: Mininet,
        benign_hosts: int,
        malicious_hosts: int,
        border_hosts: list[Host],
        edge_router: Host,
        phases: list[tuple[int, int]],

    ):

        self.net = net

        self.benign_host_count = benign_hosts
        self.malicious_host_count = malicious_hosts

        self.benign_hosts: list[Host] = []
        self.malicious_hosts: list[Host] = []

        self.border_hosts = border_hosts
        self.edge_router = edge_router

        self.edge_router_ip = edge_router.IP()

        self.phases = phases



    def create_hosts(self):

        # Create benign external hosts.
        for i in range(self.benign_host_count):

            host = self.net.addHost(f"ben{i + 1}")

            # Round-robin divided
            border = self.border_hosts[i % len(self.border_hosts)]

            self.net.addLink(host, border)

            self.benign_hosts.append(host)

        # Create malicious external hosts.
        for i in range(self.malicious_host_count):

            host = self.net.addHost(f"mal{i + 1}")

            # Round-robin divided
            border = self.border_hosts[i % len(self.border_hosts)]

            self.net.addLink(host, border)

            self.malicious_hosts.append(host)

        print("Created external hosts.")

        # How many hosts connected to each border router
        for border in self.border_hosts:
            benign = sum(
                1 for i in range(self.benign_host_count)
                if self.border_hosts[i % len(self.border_hosts)] == border
            )

            malicious = sum(
                1 for i in range(self.malicious_host_count)
                if self.border_hosts[i % len(self.border_hosts)] == border
            )

            print(
                f"[external] {border.name}: "
                f"{benign} benign, {malicious} malicious"
            )


    def ditg_command(
        self,
        duration: int,
        rate: int,
        host: Host,
        phase_number: int
    ):
        """Build the D-ITG command for a host."""

        return [
            "ITGSend",
            "-a", self.edge_router_ip,
            "-T", "UDP",
            "-C", str(rate),
            "-c", "1024",
            "-t", str(duration * 1000),
            "-l", f"/tmp/{host.name}_phase{phase_number}_log.txt"
        ]
    

    def send_traffic(
        self,
        duration: int,
        benign_rate: int,
        malicious_rate: int,
        phase_number: int
    ):
        """Start traffic generation concurrently on all external hosts."""

        processes = []

        # Start benign traffic generators.
        for host in self.benign_hosts:

            command = self.ditg_command(
                duration,
                benign_rate,
                host,
                phase_number
            )

            processes.append(
                (host, host.popen(command))
            )

        # Start malicious traffic generators.
        for host in self.malicious_hosts:

            command = self.ditg_command(
                duration,
                malicious_rate,
                host,
                phase_number
            )

            processes.append(
                (host, host.popen(command))
            )

        print(
            f"[external] Phase {phase_number}: "
            f"{duration}s, benign rate={benign_rate}, "
            f"malicious rate={malicious_rate}"
        )

        # Wait for all generators to finish before continuing.
        for host, process in processes:

            process.wait()

            if process.returncode != 0:
                print(
                    f"[external] WARNING: {host.name} "
                    f"exited with code {process.returncode}"
                )



    def start(self):
        """Start external traffic"""

        # Benign traffic always uses the first phase's rate.
        benign_rate = self.phases[0][1]

        for phase_number, (duration, malicious_rate) in enumerate(
            self.phases,
            start=0
        ):

            self.send_traffic(
                duration,
                benign_rate,
                malicious_rate,
                phase_number
            )

        print("All phases completed")


    def stop(self):
        """Stop all external traffic"""

        for host in self.benign_hosts + self.malicious_hosts:
            host.popen("killall -q ITGSend")

        print("Traffic generators stopped.")