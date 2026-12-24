#pragma once

#include <cstddef>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace pngtube {

// Leitor de JSON só com o que a cena usa. Recusa texto malformado, muito fundo ou
// com números fora do comum; quem lê um campo diz o que vale quando ele falta.
class Json {
public:
    static std::optional<Json> ler(std::string_view texto);

    const Json& operator[](std::string_view nome) const noexcept; // nulo se não há
    const std::vector<Json>& lista() const noexcept { return lista_; }
    const std::string& texto() const noexcept { return texto_; }
    bool nulo() const noexcept { return tipo_ == Tipo::nulo; }

    float numero(float padrao, float menor, float maior) const noexcept;
    int inteiro(int padrao, int menor, int maior) const noexcept;
    bool logico(bool padrao) const noexcept { return tipo_ == Tipo::logico ? numero_ != 0 : padrao; }

private:
    enum class Tipo { nulo, logico, numero, texto, lista, objeto };
    friend class LeitorDeJson;

    Tipo tipo_ = Tipo::nulo;
    double numero_ = 0;
    std::string texto_;
    std::vector<Json> lista_; // também os valores do objeto
    std::vector<std::string> nomes_;
};

} // namespace pngtube
