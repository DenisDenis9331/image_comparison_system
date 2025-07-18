import subprocess
import sys

def generate_proto():
    proto_file = "proto/feature_service.proto"
    output_dir = "."
    
    cmd = [
        sys.executable, "-m", "grpc_tools.protoc",
        f"--proto_path=proto",
        f"--python_out={output_dir}",
        f"--grpc_python_out={output_dir}",
        proto_file
    ]
    
    subprocess.run(cmd, check=True)
    print("Proto files generated successfully!")

if __name__ == "__main__":
    generate_proto()