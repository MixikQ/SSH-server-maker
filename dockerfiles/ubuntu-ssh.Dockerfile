FROM ubuntu:latest

# Избегаем интерактивных вопросов при установке
ENV DEBIAN_FRONTEND=noninteractive

# Устанавливаем SSH сервер
RUN apt-get update && \
    apt-get install -y openssh-server && \
    rm -rf /var/lib/apt/lists/*

# Настраиваем SSH
RUN echo 'PermitRootLogin yes' >> /etc/ssh/sshd_config && \
    echo 'PasswordAuthentication yes' >> /etc/ssh/sshd_config && \
    echo 'root:ubuntu' | chpasswd && \
    mkdir -p /run/sshd

# Открываем порт 22
EXPOSE 22

# Запускаем SSH сервер
CMD ["/usr/sbin/sshd", "-D"]
